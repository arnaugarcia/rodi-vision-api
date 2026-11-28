from __future__ import annotations

import logging
import mimetypes
import os
from pathlib import Path

from app.modules.reports.adapters.s3_storage import S3CompatibleVideoStorage

logger = logging.getLogger("rodi.reports.storage")


def public_base_url() -> str:
    return (
        os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
        or "http://93.189.91.223"
    )


def local_public_video_url(*, vehicle_id: str, report_id: str) -> str:
    return (
        f"{public_base_url()}/api/vehicles/{vehicle_id}/reports/{report_id}/video"
    )


def resolve_content_type(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "video/mp4"


def publish_inspection_video(
    *,
    local_path: Path,
    vehicle_id: str,
    report_id: str,
) -> dict[str, str]:
    """
    Publish the walk-around / 360 video for external playback.

    Prefer S3/R2 when configured; always also expose the API playback URL.
    Returns extras keys: videoUrl, videoStorage, videoApiUrl.
    """
    api_url = local_public_video_url(vehicle_id=vehicle_id, report_id=report_id)
    content_type = resolve_content_type(local_path)
    provider = os.getenv("VIDEO_STORAGE", "auto").strip().lower() or "auto"

    s3 = S3CompatibleVideoStorage()
    use_s3 = provider in {"s3", "r2", "auto"} and s3.available()

    if use_s3:
        suffix = local_path.suffix.lower() or ".mp4"
        key = f"inspections/{vehicle_id}/{report_id}/video{suffix}"
        try:
            cloud_url = s3.upload_video(
                local_path=local_path, key=key, content_type=content_type
            )
            logger.info(
                "Video published storage=s3 report_id=%s url=%s", report_id, cloud_url
            )
            return {
                "videoUrl": cloud_url,
                "videoStorage": "s3",
                "videoApiUrl": api_url,
                "videoKey": key,
            }
        except Exception:
            logger.exception(
                "S3 video upload failed report_id=%s — falling back to API URL",
                report_id,
            )

    logger.info(
        "Video published storage=local report_id=%s url=%s", report_id, api_url
    )
    return {
        "videoUrl": api_url,
        "videoStorage": "local",
        "videoApiUrl": api_url,
    }
