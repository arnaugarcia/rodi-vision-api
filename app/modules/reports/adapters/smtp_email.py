from __future__ import annotations

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

logger = logging.getLogger("rodi.reports.email")


class SmtpEmailSender:
    def send_report(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        pdf_path: Path,
    ) -> None:
        host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
        port = int(os.getenv("SMTP_PORT", "587"))
        user = os.getenv("SMTP_USER", "").strip()
        password = os.getenv("SMTP_PASSWORD", "").strip()
        mail_from = os.getenv("SMTP_FROM", user).strip() or user

        if not user or not password:
            raise RuntimeError(
                "SMTP_USER / SMTP_PASSWORD not configured — cannot send report email"
            )
        if not pdf_path.is_file():
            raise FileNotFoundError(f"PDF missing: {pdf_path}")

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = mail_from
        msg["To"] = to
        msg.set_content(body)
        msg.add_attachment(
            pdf_path.read_bytes(),
            maintype="application",
            subtype="pdf",
            filename=pdf_path.name,
        )

        logger.info(
            "Sending report email to=%s via %s:%s attachment=%s",
            to,
            host,
            port,
            pdf_path.name,
        )
        context = ssl.create_default_context()
        with smtplib.SMTP(host, port, timeout=60) as smtp:
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.ehlo()
            smtp.login(user, password)
            smtp.send_message(msg)
        logger.info("Email sent to=%s", to)


def default_report_email() -> str:
    return (
        os.getenv("REPORT_EMAIL_TO", "").strip()
        or "arnau.garcia.gallego@gmail.com"
    )
