from __future__ import annotations

import base64
import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path

from app.modules.reports.adapters.smtp_email import default_report_email

logger = logging.getLogger("rodi.reports.email")

RESEND_API = "https://api.resend.com/emails"
# Cloudflare in front of Resend blocks the default Python-urllib User-Agent (1010).
_USER_AGENT = "RodiVisionAPI/0.6 (+https://github.com/arnaugarcia/rodi-vision-api)"


class ResendEmailSender:
    """Free-tier Resend (100 emails/day). https://resend.com — no credit card."""

    def send_report(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        pdf_path: Path,
        html_body: str | None = None,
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
        recipients = [to]
        try:
            self._post(
                api_key=api_key,
                mail_from=mail_from,
                to=recipients,
                subject=subject,
                body=body,
                html_body=html_body,
                filename=pdf_path.name,
                content_b64=content_b64,
            )
            return
        except RuntimeError as exc:
            # Free onboarding@resend.dev can only deliver to the Resend account inbox.
            fallback = default_report_email()
            msg = str(exc)
            if (
                fallback
                and fallback.lower() != to.lower()
                and (
                    "only send testing emails to your own email" in msg.lower()
                    or "verify a domain" in msg.lower()
                )
            ):
                logger.warning(
                    "Resend rejected to=%s (testing domain). Falling back to %s",
                    to,
                    fallback,
                )
                notice = (
                    f"Original recipient: {to}\n"
                    "(Resend testing domain can only deliver to the account email.)\n\n"
                )
                fallback_html = None
                if html_body:
                    fallback_html = (
                        f'<p style="font-family:Helvetica,Arial,sans-serif;'
                        f'font-size:12px;color:#666;">'
                        f"Destinatario original: <b>{to}</b> "
                        "(dominio de prueba Resend).</p>"
                        f"{html_body}"
                    )
                self._post(
                    api_key=api_key,
                    mail_from=mail_from,
                    to=[fallback],
                    subject=f"[for {to}] {subject}",
                    body=f"{notice}{body}",
                    html_body=fallback_html,
                    filename=pdf_path.name,
                    content_b64=content_b64,
                )
                return
            raise

    def _post(
        self,
        *,
        api_key: str,
        mail_from: str,
        to: list[str],
        subject: str,
        body: str,
        filename: str,
        content_b64: str,
        html_body: str | None = None,
    ) -> None:
        payload: dict = {
            "from": mail_from,
            "to": to,
            "subject": subject,
            "text": body,
            "attachments": [{"filename": filename, "content": content_b64}],
        }
        if html_body:
            payload["html"] = html_body
        logger.info(
            "Sending report email via Resend to=%s from=%s attachment=%s",
            to,
            mail_from,
            filename,
        )
        request = urllib.request.Request(
            RESEND_API,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": _USER_AGENT,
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
