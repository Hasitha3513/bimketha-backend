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
        f"Action: {purpose}\nOne-time code: {code}\nExpires in {5 if purpose == 'link' else 10} minutes. Do not share this code."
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


def sms(settings: Settings, phone: str, code: str) -> None:
    """Optional server-configured HTTPS relay. Never follow redirects or expose codes."""
    import json
    from http.client import HTTPException as TransportError
    from http.client import HTTPSConnection
    from urllib.parse import urlsplit

    if not settings.sms_gateway or not settings.sms_token:
        raise HTTPException(503)
    url = urlsplit(settings.sms_gateway)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.query
        or url.fragment
    ):
        raise HTTPException(503)
    client = HTTPSConnection(url.hostname, url.port, timeout=5)
    try:
        client.request(
            "POST",
            url.path or "/",
            json.dumps({"to": phone, "code": code, "expires_seconds": 300}),
            {
                "Authorization": "Bearer " + settings.sms_token.get_secret_value(),
                "Content-Type": "application/json",
            },
        )
        if client.getresponse().status not in (200, 201, 202, 204):
            raise HTTPException(503)
    except OSError, TransportError:
        raise HTTPException(503) from None
    finally:
        client.close()
