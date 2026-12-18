"""Minimal SMTP delivery for password-recovery emails."""

from email.message import EmailMessage
import smtplib
from urllib.parse import quote

from app.core.config import settings


def password_recovery_is_configured() -> bool:
    transport_ready = settings.smtp_use_ssl or settings.smtp_starttls
    return bool(
        transport_ready
        and all(
            value.strip()
            for value in (
                settings.smtp_host,
                settings.smtp_username,
                settings.smtp_password,
                settings.smtp_from_email,
                settings.public_app_url,
            )
        )
    )


def send_password_recovery_email(recipient: str, token: str) -> None:
    """Send a single-use recovery link. Never log or return the token."""
    if not password_recovery_is_configured():
        raise RuntimeError("Password recovery email is not configured")

    # The fragment never reaches the web server or Referer headers.
    reset_url = (
        f"{settings.public_app_url.rstrip('/')}/#password_reset="
        f"{quote(token, safe='')}"
    )
    message = EmailMessage()
    message["Subject"] = "Reset your CloudTune password"
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message.set_content(
        "A password reset was requested for your CloudTune account.\n\n"
        "Use this single-use link within 30 minutes:\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can ignore this email. "
        "Your existing password remains unchanged.\n"
    )

    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            timeout=10,
        ) as server:
            server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(message)


def deliver_password_recovery_email(recipient: str, token: str) -> None:
    """Background task wrapper that never emits the token or recipient."""
    try:
        send_password_recovery_email(recipient, token)
    except Exception:
        # Tokens expire quickly and the next request invalidates outstanding ones.
        # The outward request response is identical for all email addresses.
        import logging

        logging.getLogger(__name__).warning(
            "CloudTune password recovery email delivery failed."
        )
