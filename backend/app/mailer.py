"""Sending email from the site (login codes): through an email account over SMTP, or, in
development, to the backend log."""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from . import config

log = logging.getLogger(__name__)

_TIMEOUT = 15  # seconds, for each step of talking to the mail server
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class MailError(Exception):
    """The email could not be sent."""


def delivery() -> str | None:
    """How the site sends email: "smtp" when an email account is set up, "log" in development
    mode, None when it cannot send email at all."""
    if config.SMTP_USERNAME and config.SMTP_PASSWORD:
        return "smtp"
    if config.EMAIL_CODES_IN_LOG:
        return "log"
    return None


def send(to: str, subject: str, body: str, html: str | None = None) -> None:
    """Send an email: plain text, and an HTML version of the same if one is given (the reader's
    email program shows whichever it prefers). Raises MailError if it did not go out."""
    mode = delivery()
    if mode is None:
        raise MailError("no email account is set up")
    try:
        message = EmailMessage()
        message["From"] = formataddr((config.SITE_NAME, config.SMTP_FROM or "no-reply@localhost"))
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        if html is not None:
            message.add_alternative(html, subtype="html")  # after the text: the last version is preferred
    except ValueError as exc:  # a line break in an address or the subject
        raise MailError(f"not a sendable email: {exc}") from exc

    if mode == "log":
        log.warning("EMAIL NOT SENT (EMAIL_CODES_IN_LOG is on). To: %s | Subject: %s\n%s", to, subject, body)
        return
    try:
        _send_smtp(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise MailError(f"{type(exc).__name__}: {exc}") from exc


def _send_smtp(message: EmailMessage) -> None:
    host, port, security = config.SMTP_HOST, config.SMTP_PORT, config.SMTP_SECURITY
    if security not in ("starttls", "ssl") and host not in _LOCAL_HOSTS:
        # The account's password must never cross the network unencrypted.
        raise MailError('SMTP_SECURITY must be "starttls" or "ssl" for a mail server on another machine')
    encryption = ssl.create_default_context()  # checks the mail server's certificate
    if security == "ssl":
        server = smtplib.SMTP_SSL(host, port, timeout=_TIMEOUT, context=encryption)
    else:
        server = smtplib.SMTP(host, port, timeout=_TIMEOUT)
    with server:
        if security == "starttls":
            server.starttls(context=encryption)
        server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
        server.send_message(message)
