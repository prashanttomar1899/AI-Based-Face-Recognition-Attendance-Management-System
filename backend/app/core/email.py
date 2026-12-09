"""SMTP email delivery helper for Admin password recovery."""

import logging
import smtplib
from email.message import EmailMessage

from app.config.settings import get_settings

logger = logging.getLogger(__name__)


def is_smtp_configured() -> bool:
    """Return True when required SMTP environment variables are present."""
    settings = get_settings()
    return bool(
        settings.smtp_host.strip()
        and settings.smtp_port
        and settings.smtp_from.strip()
    )


def send_password_reset_email(recipient_email: str, reset_url: str, admin_name: str) -> None:
    """Send a password reset link via configured SMTP server.

    Never logs the reset_url or token. Raises RuntimeError on delivery failure.
    """
    settings = get_settings()
    if not is_smtp_configured():
        raise RuntimeError("SMTP email configuration is incomplete.")

    msg = EmailMessage()
    msg["Subject"] = f"{settings.app_name} — Admin Password Reset"
    msg["From"] = settings.smtp_from.strip()
    msg["To"] = recipient_email
    msg.set_content(
        f"Hello {admin_name},\n\n"
        f"A password reset was requested for your {settings.app_name} Administrator account.\n\n"
        f"Open the single-use link below within {settings.password_reset_expire_minutes} minutes "
        f"to set a new password:\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this reset, you can safely ignore this email.\n"
    )

    try:
        with smtplib.SMTP(settings.smtp_host.strip(), int(settings.smtp_port), timeout=15) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_user.strip() and settings.smtp_password:
                server.login(settings.smtp_user.strip(), settings.smtp_password)
            server.send_message(msg)
    except Exception as exc:
        logger.error("Failed to send password reset email: %s", type(exc).__name__)
        raise RuntimeError("Failed to deliver password reset email.") from exc
