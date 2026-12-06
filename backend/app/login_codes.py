"""Logging in with a one-time code sent by email.

start() makes a 6-digit code for an email address and emails it. check() takes a code back.

- A code works once, for ten minutes, and only the newest code for an address counts.
- After five wrong tries a code is dead, so guessing gets five chances in a million.
- An address can be sent one code a minute and ten unused codes a day, and the whole site a
  hundred unused codes an hour, so the site cannot be used to flood a mailbox.
- Only a keyed hash of a code is stored. Someone who reads the database cannot log in with it.
"""
import hashlib
import hmac
import logging
import secrets
import time

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from . import config, mailer
from .models import LoginCode

log = logging.getLogger(__name__)

CODE_DIGITS = 6
CODE_MINUTES = 10
MAX_TRIES = 5
RESEND_SECONDS = 60
MAX_CODES_PER_DAY = 10  # for one address, counting codes that were not used
MAX_CODES_PER_HOUR = 100  # for the whole site, counting codes that were not used

_WRONG = "That code is not right, or it has expired. Check the newest email, or ask for a new code."
_TOO_MANY_TRIES = "Too many wrong tries. Please ask for a new code."


def enabled() -> bool:
    return mailer.delivery() is not None


def _now() -> int:
    return int(time.time())


def _hash(email: str, code: str) -> str:
    """Keyed with the site's secret: with only a million possible codes, a plain hash could be
    reversed by trying them all."""
    return hmac.new(config.SECRET_KEY.encode(), f"login-code:{email}:{code}".encode(), hashlib.sha256).hexdigest()


def start(db: Session, email: str) -> None:
    """Email a new login code to `email`. Says nothing about whether the address has an account."""
    if not enabled():
        raise HTTPException(404, "Logging in with an emailed code is not set up on this site")
    now = _now()
    db.execute(delete(LoginCode).where(LoginCode.created_at < now - 24 * 3600)  # long dead
               .execution_options(synchronize_session=False))
    unused = db.scalars(select(LoginCode).where(LoginCode.email == email).order_by(LoginCode.id.desc())).all()
    if unused and now - unused[0].created_at < RESEND_SECONDS:
        raise HTTPException(429, "A code was just sent to this address. Please wait a minute before asking for another.")
    if len(unused) >= MAX_CODES_PER_DAY:
        raise HTTPException(429, "Too many codes were asked for this address today. "
                                 "Please try again tomorrow, or log in another way.")
    busy = db.scalar(select(func.count()).select_from(LoginCode).where(LoginCode.created_at > now - 3600))
    if busy >= MAX_CODES_PER_HOUR:
        raise HTTPException(429, "Too many login codes are being asked for right now. Please try again in a little while.")

    code = f"{secrets.randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"
    row = LoginCode(email=email, code_hash=_hash(email, code), created_at=now,
                    expires_at=now + CODE_MINUTES * 60, tries=0)
    db.add(row)
    db.commit()  # before the email goes out, so a second request already sees this one
    try:
        mailer.send(
            email,
            f"{code} is your {config.SITE_NAME} login code",
            f"Your login code for {config.SITE_NAME} is:\n\n    {code}\n\n"
            f"It works once and expires in {CODE_MINUTES} minutes.\n\n"
            "If you did not ask for this code, you can ignore this email. Nobody can log in without the code.\n",
        )
    except mailer.MailError as exc:
        db.delete(row)  # so the person can try again at once
        db.commit()
        log.warning("Login code email to %s was not sent (%s)", email, exc)
        raise HTTPException(502, "The email with your code could not be sent. Please try again in a moment.") from exc


def check(db: Session, email: str, code: str) -> None:
    """Accept `code` for `email`, or raise. A right code is used up."""
    if not enabled():
        raise HTTPException(404, "Logging in with an emailed code is not set up on this site")
    newest = db.execute(select(LoginCode.id, LoginCode.code_hash, LoginCode.expires_at)
                        .where(LoginCode.email == email).order_by(LoginCode.id.desc()).limit(1)).first()
    if newest is None or _now() >= newest.expires_at:
        raise HTTPException(400, _WRONG)
    # Count the try before looking at the code, in one statement, so that tries made at the
    # same moment cannot each be counted as the fifth.
    counted = db.execute(update(LoginCode).where(LoginCode.id == newest.id, LoginCode.tries < MAX_TRIES)
                         .values(tries=LoginCode.tries + 1).execution_options(synchronize_session=False))
    db.commit()
    if counted.rowcount != 1:
        raise HTTPException(400, _TOO_MANY_TRIES)
    if not hmac.compare_digest(newest.code_hash, _hash(email, code)):
        tries = db.scalar(select(LoginCode.tries).where(LoginCode.id == newest.id))
        raise HTTPException(400, _TOO_MANY_TRIES if tries is not None and tries >= MAX_TRIES else _WRONG)
    # A code works once: of two requests with the right code, only one deletes the row.
    used = db.execute(delete(LoginCode).where(LoginCode.id == newest.id)
                      .execution_options(synchronize_session=False))
    db.commit()
    if used.rowcount != 1:
        raise HTTPException(400, _WRONG)
