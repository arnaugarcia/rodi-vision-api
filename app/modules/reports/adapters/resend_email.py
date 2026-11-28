from __future__ import annotations

import base64
import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path

logger = logging.getLogger("rodi.reports.email")

RESEND_API = "https://api.resend.com/emails"


class ResendEmailSender:
    """Free-tier Resend (100 emails/day). https://resend.com — no credit card."""

    def send_report(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        pdf_path: Path,
    ) -> None:
        api_key = os.getenv("RESEND_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError(
                "RESEND_API_KEY not configured — create a free key at https://resend.com/api-keys"
            )
        if not pdf_path.is_file():
            raise FileNotFoundError(f"PDF missing: {pdf_path}")

        mail_from = (
            os.getenv("SMTP_FROM", "").strip()
            or os.getenv("RESEND_FROM", "").strip()
            or "Rodi Vision <onboarding@resend.dev>"
        )
        content_b64 = base64.b64encode(pdf_path.read_bytes()).decode("ascii")
        payload = {
            "from": mail_from,
            "to": [to],
            "subject": subject,
            "text": body,
            "attachments": [
                {
                    "filename": pdf_path.name,
                    "content": content_b64,
                }
            ],
        }

        logger.info(
            "Sending report email via Resend to=%s from=%s attachment=%s",
            to,
            mail_from,
            pdf_path.name,
        )
        request = urllib.request.Request(
            RESEND_API,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read().decode("utf-8", errors="replace")
                status = response.status
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            logger.error("Resend failed status=%s body=%s", exc.code, err_body[:500])
            raise RuntimeError(
                f"Resend email failed ({exc.code}): {err_body[:300]}"
            ) from exc

        data = json.loads(raw) if raw else {}
        logger.info("Resend email sent to=%s id=%s status=%s", to, data.get("id"), status)
