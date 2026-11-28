from __future__ import annotations

import base64
import logging
import os
from pathlib import Path

import httpx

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
        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                RESEND_API,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if response.status_code >= 400:
            logger.error(
                "Resend failed status=%s body=%s",
                response.status_code,
                response.text[:500],
            )
            raise RuntimeError(
                f"Resend email failed ({response.status_code}): {response.text[:300]}"
            )
        data = response.json() if response.content else {}
        logger.info("Resend email sent to=%s id=%s", to, data.get("id"))
