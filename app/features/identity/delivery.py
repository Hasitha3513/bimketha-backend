import smtplib
import ssl
from email.message import EmailMessage

from fastapi import HTTPException

from app.core.config import Settings


def send(settings: Settings, email: str, purpose: str, code: str) -> None:
    if (
        not settings.smtp_host
        or not settings.mail_sender
        or bool(settings.smtp_user) != bool(settings.smtp_password)
    ):
        raise HTTPException(503)
    message = EmailMessage()
    message["From"] = settings.mail_sender
    message["To"] = email
    message["Subject"] = "BIMKETHA account verification"
    message.set_content(
        f"Action: {purpose}\nOne-time code: {code}\nExpires in 10 minutes. Do not share this code."
    )
    try:
        with smtplib.SMTP_SSL(
            settings.smtp_host, 465, timeout=5, context=ssl.create_default_context()
        ) as client:
            if settings.smtp_user and settings.smtp_password:
                client.login(
                    settings.smtp_user, settings.smtp_password.get_secret_value()
                )
            client.send_message(message)
    except OSError:
        raise HTTPException(503) from None
