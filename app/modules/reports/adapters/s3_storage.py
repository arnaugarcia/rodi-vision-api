from __future__ import annotations

import hashlib
import hmac
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("rodi.reports.storage")


class S3CompatibleVideoStorage:
    """
    Upload inspection videos to S3-compatible object storage (Cloudflare R2, AWS, B2, MinIO).

    Env:
      S3_ENDPOINT          e.g. https://<ACCOUNT_ID>.r2.cloudflarestorage.com
      S3_ACCESS_KEY
      S3_SECRET_KEY
      S3_BUCKET
      S3_REGION            default auto (R2) / us-east-1
      S3_PUBLIC_BASE_URL   optional public prefix (https://pub-xxx.r2.dev).
                           If unset, returns a 7-day presigned GET URL.
    """

    name = "s3"

    def available(self) -> bool:
        return bool(
            os.getenv("S3_ENDPOINT", "").strip()
            and os.getenv("S3_ACCESS_KEY", "").strip()
            and os.getenv("S3_SECRET_KEY", "").strip()
            and os.getenv("S3_BUCKET", "").strip()
        )

    def upload_video(
        self,
        *,
        local_path: Path,
        key: str,
        content_type: str,
    ) -> str:
        if not self.available():
            raise RuntimeError("S3 storage is not configured")
        if not local_path.is_file():
            raise FileNotFoundError(local_path)

        cfg = _config()
        data = local_path.read_bytes()
        url = f"{cfg['endpoint']}/{cfg['bucket']}/{urllib.parse.quote(key, safe='/')}"
        amz_date, date_stamp = _amz_dates()
        payload_hash = hashlib.sha256(data).hexdigest()
        host = urllib.parse.urlparse(cfg["endpoint"]).netloc
        canonical_uri = f"/{cfg['bucket']}/{key}"
        canonical_headers = (
            f"content-type:{content_type}\n"
            f"host:{host}\n"
            f"x-amz-content-sha256:{payload_hash}\n"
            f"x-amz-date:{amz_date}\n"
        )
        signed_headers = "content-type;host;x-amz-content-sha256;x-amz-date"
        canonical_request = "\n".join(
            [
                "PUT",
                canonical_uri,
                "",
                canonical_headers,
                signed_headers,
                payload_hash,
            ]
        )
        credential_scope = f"{date_stamp}/{cfg['region']}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                credential_scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        signature = _sign(
            cfg["secret_key"], date_stamp, cfg["region"], "s3", string_to_sign
        )
        authorization = (
            f"AWS4-HMAC-SHA256 Credential={cfg['access_key']}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )

        request = urllib.request.Request(
            url,
            data=data,
            method="PUT",
            headers={
                "Content-Type": content_type,
                "Host": host,
                "x-amz-content-sha256": payload_hash,
                "x-amz-date": amz_date,
                "Authorization": authorization,
                "User-Agent": "RodiVisionAPI/0.6",
            },
        )
        logger.info(
            "Uploading video to S3 bucket=%s key=%s bytes=%d",
            cfg["bucket"],
            key,
            len(data),
        )
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                status = response.status
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            logger.error("S3 upload failed status=%s body=%s", exc.code, body[:500])
            raise RuntimeError(f"S3 upload failed ({exc.code}): {body[:300]}") from exc

        play_url = self.playback_url(key)
        logger.info("S3 upload ok status=%s url=%s", status, play_url[:120])
        return play_url

    def playback_url(self, key: str) -> str:
        public_base = os.getenv("S3_PUBLIC_BASE_URL", "").strip().rstrip("/")
        if public_base:
            return f"{public_base}/{urllib.parse.quote(key, safe='/')}"
        # R2 max presign TTL is 7 days.
        return presign_get(key, expires_sec=7 * 24 * 3600)

    def ensure_bucket(self) -> None:
        """Create the bucket if it does not exist (idempotent)."""
        if not self.available():
            raise RuntimeError("S3 storage is not configured")
        cfg = _config()
        url = f"{cfg['endpoint']}/{cfg['bucket']}"
        amz_date, date_stamp = _amz_dates()
        host = urllib.parse.urlparse(cfg["endpoint"]).netloc
        payload_hash = hashlib.sha256(b"").hexdigest()
        canonical_uri = f"/{cfg['bucket']}"
        canonical_headers = (
            f"host:{host}\n"
            f"x-amz-content-sha256:{payload_hash}\n"
            f"x-amz-date:{amz_date}\n"
        )
        signed_headers = "host;x-amz-content-sha256;x-amz-date"
        canonical_request = "\n".join(
            ["PUT", canonical_uri, "", canonical_headers, signed_headers, payload_hash]
        )
        credential_scope = f"{date_stamp}/{cfg['region']}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                credential_scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        signature = _sign(
            cfg["secret_key"], date_stamp, cfg["region"], "s3", string_to_sign
        )
        authorization = (
            f"AWS4-HMAC-SHA256 Credential={cfg['access_key']}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        request = urllib.request.Request(
            url,
            data=b"",
            method="PUT",
            headers={
                "Host": host,
                "x-amz-content-sha256": payload_hash,
                "x-amz-date": amz_date,
                "Authorization": authorization,
                "User-Agent": "RodiVisionAPI/0.6",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                logger.info("S3 bucket ensure status=%s bucket=%s", response.status, cfg["bucket"])
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            # 409 BucketAlreadyOwnedByYou / BucketAlreadyExists are fine.
            if exc.code in {409, 200}:
                logger.info("S3 bucket already exists bucket=%s", cfg["bucket"])
                return
            if "BucketAlreadyOwnedByYou" in body or "BucketAlreadyExists" in body:
                logger.info("S3 bucket already exists bucket=%s", cfg["bucket"])
                return
            logger.error("S3 create bucket failed status=%s body=%s", exc.code, body[:500])
            raise RuntimeError(f"S3 create bucket failed ({exc.code}): {body[:300]}") from exc


def presign_get(key: str, *, expires_sec: int = 604800) -> str:
    cfg = _config()
    amz_date, date_stamp = _amz_dates()
    host = urllib.parse.urlparse(cfg["endpoint"]).netloc
    credential_scope = f"{date_stamp}/{cfg['region']}/s3/aws4_request"
    credential = f"{cfg['access_key']}/{credential_scope}"
    canonical_uri = f"/{cfg['bucket']}/{key}"
    params = {
        "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
        "X-Amz-Credential": credential,
        "X-Amz-Date": amz_date,
        "X-Amz-Expires": str(expires_sec),
        "X-Amz-SignedHeaders": "host",
    }
    canonical_query = "&".join(
        f"{urllib.parse.quote(k, safe='')}={urllib.parse.quote(v, safe='~')}"
        for k, v in sorted(params.items())
    )
    canonical_headers = f"host:{host}\n"
    canonical_request = "\n".join(
        [
            "GET",
            canonical_uri,
            canonical_query,
            canonical_headers,
            "host",
            "UNSIGNED-PAYLOAD",
        ]
    )
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            credential_scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )
    signature = _sign(cfg["secret_key"], date_stamp, cfg["region"], "s3", string_to_sign)
    return (
        f"{cfg['endpoint']}{canonical_uri}?{canonical_query}"
        f"&X-Amz-Signature={signature}"
    )


def _config() -> dict[str, str]:
    return {
        "endpoint": os.getenv("S3_ENDPOINT", "").strip().rstrip("/"),
        "access_key": os.getenv("S3_ACCESS_KEY", "").strip(),
        "secret_key": os.getenv("S3_SECRET_KEY", "").strip(),
        "bucket": os.getenv("S3_BUCKET", "").strip(),
        "region": os.getenv("S3_REGION", "auto").strip() or "auto",
    }


def _amz_dates() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")


def _sign(secret: str, date_stamp: str, region: str, service: str, string_to_sign: str) -> str:
    def _hmac(key: bytes, msg: str) -> bytes:
        return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

    k_date = _hmac(("AWS4" + secret).encode("utf-8"), date_stamp)
    k_region = _hmac(k_date, region)
    k_service = _hmac(k_region, service)
    k_signing = _hmac(k_service, "aws4_request")
    return hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
