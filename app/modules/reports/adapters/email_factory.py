from __future__ import annotations

import logging
import os

from app.modules.reports.adapters.resend_email import ResendEmailSender
from app.modules.reports.adapters.smtp_email import SmtpEmailSender
from app.modules.reports.ports.email import EmailPort

logger = logging.getLogger("rodi.reports.email")


def resolve_email_sender() -> EmailPort:
    """
    Free default: Resend (https://resend.com — 100 emails/day, no credit card).

    EMAIL_PROVIDER:
      - resend  → HTTPS API (preferred)
      - smtp    → generic SMTP (Gmail / Brevo / Resend SMTP / …)
    """
    provider = os.getenv("EMAIL_PROVIDER", "resend").strip().lower() or "resend"
    if provider == "resend":
        if os.getenv("RESEND_API_KEY", "").strip():
            logger.info("Email provider=resend (API)")
            return ResendEmailSender()
        # Fall through to SMTP if they set Resend SMTP password as SMTP_PASSWORD
        if os.getenv("SMTP_PASSWORD", "").strip():
            _apply_resend_smtp_defaults()
            logger.info("Email provider=resend via SMTP (SMTP_PASSWORD set)")
            return SmtpEmailSender()
        logger.info("Email provider=resend (API) — will fail until RESEND_API_KEY is set")
        return ResendEmailSender()

    if provider == "smtp":
        logger.info("Email provider=smtp host=%s", os.getenv("SMTP_HOST", "smtp.gmail.com"))
        return SmtpEmailSender()

    raise RuntimeError(f"Unknown EMAIL_PROVIDER '{provider}' (use resend|smtp)")


def _apply_resend_smtp_defaults() -> None:
    os.environ.setdefault("SMTP_HOST", "smtp.resend.com")
    os.environ.setdefault("SMTP_PORT", "587")
    os.environ.setdefault("SMTP_USER", "resend")
    if not os.getenv("SMTP_FROM", "").strip():
        os.environ["SMTP_FROM"] = "Rodi Vision <onboarding@resend.dev>"
