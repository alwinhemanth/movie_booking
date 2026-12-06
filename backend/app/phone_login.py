"""Logging in with a phone number: an OTP is texted to the number, and entering it logs the
customer in.

How the OTP gets there (delivery()):

- "twilio": Twilio's Verify service makes the code, texts it and checks it. A code lasts ten
  minutes and allows five tries; those are Twilio's rules, and they match the site's own.
- "log": development only. The site makes the code itself (app/login_codes.py) and writes it
  to the backend log instead of texting it.

Either way the site applies its own limits on asking for a code before anything is sent: every
text costs money, and nobody should be able to flood a phone with them. For the same reason
only Indian mobile numbers are accepted: texts to other countries cost more, and paying sites
to text far-away numbers is a known fraud.
"""
import base64
import logging
import re
import urllib.parse

from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import config, login_codes
from .remote import NoAnswer, is_safe_url
from .remote import request_json as _request

log = logging.getLogger(__name__)

COUNTRY_CODE = "+91"
_MOBILE = re.compile(r"[6-9][0-9]{9}")  # Indian mobile numbers: ten digits, starting 6 to 9

_WRONG = "That OTP is not right. Check the newest text message and try again."
_EXPIRED = "That OTP has expired or was already used. Please ask for a new one."
_TOO_MANY_TRIES = "Too many wrong tries. Please wait ten minutes, then ask for a new OTP."


def delivery() -> str | None:
    """How OTPs are sent: "twilio", "log" (development), or None when phone login is off."""
    if config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and config.TWILIO_VERIFY_SERVICE_SID:
        return "twilio"
    if config.SMS_CODES_IN_LOG:
        return "log"
    return None


def _mode() -> str:
    mode = delivery()
    if mode is None:
        raise HTTPException(404, "Logging in with a phone number is not set up on this site")
    return mode


def normalise(raw: str) -> str:
    """An Indian mobile number as typed ("98765 43210", "+91-98765-43210", "09876543210") in
    the one form used everywhere else: "+919876543210"."""
    digits = re.sub(r"[\s\-().]", "", raw)
    if digits.startswith("+91"):
        digits = digits[3:]
    elif len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not _MOBILE.fullmatch(digits):
        raise HTTPException(422, "Enter a 10-digit Indian mobile number.")
    return COUNTRY_CODE + digits


def national(phone: str) -> str:
    """The ten digits of a normalised number."""
    return phone[len(COUNTRY_CODE):]


def pretty(phone: str) -> str:
    """A normalised number the way people write it: +91 98765 43210."""
    digits = national(phone)
    return f"{COUNTRY_CODE} {digits[:5]} {digits[5:]}"


def _masked(phone: str) -> str:
    """For the log: enough of a number to recognise it, not enough to call it."""
    return f"{COUNTRY_CODE}******{phone[-4:]}"


def start(db: Session, phone: str) -> None:
    """Text an OTP to the (normalised) number. Says nothing about whether it has an account."""
    if _mode() == "log":
        login_codes.start(db, phone, lambda code: _write_to_log(phone, code), phone=True)
        return
    note_id = login_codes.reserve(db, phone, phone=True)
    try:
        _twilio_send(phone)
    except HTTPException:
        login_codes.release(db, note_id)  # nothing was sent, so nothing to wait for
        raise


def check(db: Session, phone: str, code: str) -> None:
    """Accept the OTP for the (normalised) number, or raise. A right OTP is used up."""
    if _mode() == "log":
        login_codes.check(db, phone, code, phone=True)
        return
    if not login_codes.waiting(db, phone):
        # Twilio is only asked about a number this site texted in the last ten minutes.
        # Otherwise anyone could use the site to try codes on Twilio, for any number.
        raise HTTPException(400, _EXPIRED)
    _twilio_check(phone, code)
    login_codes.forget(db, phone)  # texts that led to a login do not count against the number


def _write_to_log(phone: str, code: str) -> None:
    log.warning("SMS NOT SENT (SMS_CODES_IN_LOG is on). To: %s | OTP: %s", phone, code)


# ---- Twilio Verify -------------------------------------------------------------

def _twilio(action: str, form: dict) -> tuple[int, dict]:
    """POST to the Verify service. Returns (status, JSON answer)."""
    service = urllib.parse.quote(config.TWILIO_VERIFY_SERVICE_SID, safe="")
    url = f"{config.TWILIO_VERIFY_URL.rstrip('/')}/Services/{service}/{action}"
    if not is_safe_url(url):
        log.warning("Phone login: TWILIO_VERIFY_URL is not an https address")
        raise HTTPException(502, "The OTP service is not set up correctly. Please try again later.")
    login = f"{config.TWILIO_ACCOUNT_SID}:{config.TWILIO_AUTH_TOKEN}".encode()
    try:
        return _request(url, form=form, headers={"Authorization": "Basic " + base64.b64encode(login).decode("ascii")})
    except NoAnswer as exc:
        log.warning("Phone login: no usable answer from Twilio (%s)", exc)
        raise HTTPException(502, "The OTP service could not be reached. Please try again in a moment.") from exc


def _refused(phone: str, what: str, status: int, answer: dict) -> HTTPException:
    """Twilio said no in a way the customer cannot fix. Its error number is safe to show, and
    tells whoever runs the site what to look up (https://www.twilio.com/docs/api/errors)."""
    number = answer.get("code")
    log.warning("Phone login: Twilio refused to %s %s: HTTP %s, error %s (%s)", what, _masked(phone), status,
                number, answer.get("message", ""))
    shown = f" (error {number})" if isinstance(number, int) else ""
    return HTTPException(502, f"The OTP service did not accept the request{shown}. Please try again later.")


def _twilio_send(phone: str) -> None:
    status, answer = _twilio("Verifications", {"To": phone, "Channel": "sms"})
    if status in (200, 201) and answer.get("status") == "pending":
        return
    if status == 429 or answer.get("code") == 60203:  # Twilio's own limit on texts to one number
        raise HTTPException(429, "Too many OTPs were asked for this number. Please try again in a little while.")
    if answer.get("code") in (60200, 60205):  # not a number Twilio can text (wrong, or a landline)
        raise HTTPException(400, "An OTP can't be sent to that number. Check it and try again.")
    raise _refused(phone, "text", status, answer)


def _twilio_check(phone: str, code: str) -> None:
    status, answer = _twilio("VerificationCheck", {"To": phone, "Code": code})
    if status == 200 and answer.get("status") == "approved" and answer.get("valid") is True:
        return
    if status == 200:  # still pending: the code was wrong
        raise HTTPException(400, _WRONG)
    if status == 404:  # Twilio forgets an OTP once it is used, expired or out of tries
        raise HTTPException(400, _EXPIRED)
    if status == 429 or answer.get("code") == 60202:
        raise HTTPException(400, _TOO_MANY_TRIES)
    raise _refused(phone, "check the OTP for", status, answer)
