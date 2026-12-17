"""Optional SMTP notifications with certificate verification and no relay fallback."""

import smtplib
import ssl
from email.message import EmailMessage

from .config import load_config


def smtp_settings():
    """Validate configuration before a watch starts. No network access here."""
    mail = load_config()["email"]
    keys = ("mail_host", "mail_user", "mail_pass", "sender")
    if not all(isinstance(mail.get(k), str) and mail[k].strip() for k in keys):
        return None
    addresses = mail.get("receivers")
    if isinstance(addresses, str):
        addresses = addresses.split(",")
    if not isinstance(addresses, list) or not all(
        isinstance(a, str) for a in addresses
    ):
        return None
    to = [a.strip() for a in addresses if a.strip()]
    port = str(mail.get("mail_port") or 465)
    if port not in ("465", "587") or not to:
        return None
    if any("\r" in a or "\n" in a or "@" not in a for a in [mail["sender"], *to]):
        return None
    return {**mail, "receivers": to, "mail_port": int(port)}


def send_email(title, content):
    """Send one message. A failed QUIT must never cause a second delivery."""
    settings = smtp_settings()
    if not settings:
        return False
    message = EmailMessage()
    message["From"] = settings["sender"]
    message["To"] = ", ".join(settings["receivers"])
    message["Subject"] = title
    message.set_content(content)
    smtp = None
    try:
        tls = ssl.create_default_context()
        host, port = settings["mail_host"], settings["mail_port"]
        if port == 587:
            smtp = smtplib.SMTP(host, port, timeout=10)
            smtp.starttls(context=tls)
        else:
            smtp = smtplib.SMTP_SSL(host, port, timeout=10, context=tls)
        smtp.login(settings["mail_user"], settings["mail_pass"])
        refused = smtp.send_message(
            message, from_addr=settings["sender"], to_addrs=settings["receivers"]
        )
        return not refused
    except (OSError, smtplib.SMTPException, ValueError):
        return False
    finally:
        if smtp:
            try:
                smtp.quit()
            except (OSError, smtplib.SMTPException):
                smtp.close()
