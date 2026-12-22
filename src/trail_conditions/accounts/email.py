"""Deliver account links through a configured SMTP server."""

from email.message import EmailMessage
from smtplib import SMTP, SMTPException
from ssl import create_default_context

from trail_conditions.config import Settings


class EmailDeliveryError(RuntimeError):
    """Delivery failed without exposing addresses, credentials, or message details."""


def send_account_link(settings: Settings, recipient: str, subject: str, link: str) -> None:
    capture = settings.auth_email_mode == "capture"
    message = EmailMessage()
    message["From"] = settings.auth_email_from
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(f"{subject} using this link:\n\n{link}\n\nIgnore this message if you did not request it.")
    try:
        with SMTP(
            settings.auth_smtp_host or "mailpit",
            settings.auth_smtp_port or (1025 if capture else 587),
            timeout=5,
        ) as smtp:
            if not capture:
                smtp.starttls(context=create_default_context())
                if settings.auth_smtp_username and settings.auth_smtp_password:
                    smtp.login(settings.auth_smtp_username, settings.auth_smtp_password.get_secret_value())
            smtp.send_message(message)
    except (OSError, SMTPException):
        raise EmailDeliveryError("Account email delivery failed") from None
