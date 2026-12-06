"""One-time login codes: the rules shared by logging in with an email address and logging in
with a phone number.

start() makes a 6-digit code for a recipient and hands it to `send` to deliver. check() takes
a code back.

- A code works once, for ten minutes, and only the newest code for a recipient counts.
- After five wrong tries a code is dead, so guessing gets five chances in a million.
- A recipient can be sent one code a minute and a few unused codes a day, and the whole site
  only so many an hour, so the site cannot be used to flood a mailbox or a phone, and texts,
  which cost money, cannot run away.
- Only a keyed hash of a code is stored. Someone who reads the database cannot log in with it.

An SMS service that makes and checks codes itself still goes through reserve(), release(),
waiting() and forget(), so the limits on asking are the same whoever makes the code.
"""
import hashlib
import hmac
import logging
import secrets
import time

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from . import config
from .models import LoginCode

log = logging.getLogger(__name__)

CODE_DIGITS = 6
CODE_MINUTES = 10
MAX_TRIES = 5
RESEND_SECONDS = 60
# Counting only codes that were not used to log in:
MAX_CODES_PER_DAY = 10  # emailed to one address
MAX_CODES_PER_HOUR = 100  # emailed by the whole site
MAX_TEXTS_PER_DAY = 5  # texted to one phone number
MAX_TEXTS_PER_HOUR = 50  # texted by the whole site


class NotSent(Exception):
    """`send` could not deliver the code."""


def _now() -> int:
    return int(time.time())


def _hash(recipient: str, code: str) -> str:
    """Keyed with the site's secret: with only a million possible codes, a plain hash could be
    reversed by trying them all."""
    return hmac.new(config.SECRET_KEY.encode(), f"login-code:{recipient}:{code}".encode(), hashlib.sha256).hexdigest()


def reserve(db: Session, recipient: str, *, phone: bool = False) -> int:
    """Note that a code is about to be sent to `recipient`, or refuse because it is too soon
    or there have been too many. Returns the note's ID. Says nothing about whether the
    recipient has an account. `phone` is whether the recipient is a phone number."""
    where = "number" if phone else "address"
    per_day = MAX_TEXTS_PER_DAY if phone else MAX_CODES_PER_DAY
    per_hour = MAX_TEXTS_PER_HOUR if phone else MAX_CODES_PER_HOUR
    now = _now()
    db.execute(delete(LoginCode).where(LoginCode.created_at < now - 24 * 3600)  # long dead
               .execution_options(synchronize_session=False))
    unused = db.scalars(select(LoginCode).where(LoginCode.recipient == recipient).order_by(LoginCode.id.desc())).all()
    if unused and now - unused[0].created_at < RESEND_SECONDS:
        raise HTTPException(429, f"A code was just sent to this {where}. Please wait a minute before asking for another.")
    if len(unused) >= per_day:
        raise HTTPException(429, f"Too many codes were asked for this {where} today. "
                                 "Please try again tomorrow, or log in another way.")
    same_kind = LoginCode.recipient.like("+%") if phone else LoginCode.recipient.not_like("+%")
    busy = db.scalar(select(func.count()).select_from(LoginCode).where(LoginCode.created_at > now - 3600, same_kind))
    if busy >= per_hour:
        raise HTTPException(429, "Too many login codes are being asked for right now. Please try again in a little while.")

    # No hash yet: nothing matches an empty one.
    row = LoginCode(recipient=recipient, code_hash="", created_at=now, expires_at=now + CODE_MINUTES * 60, tries=0)
    db.add(row)
    db.commit()  # before the code goes out, so a second request already sees this one
    return row.id


def release(db: Session, note_id: int) -> None:
    """Take back a note from reserve(): the code never went out, so the person can ask again at once."""
    db.execute(delete(LoginCode).where(LoginCode.id == note_id).execution_options(synchronize_session=False))
    db.commit()


def waiting(db: Session, recipient: str) -> bool:
    """Whether a code was sent to `recipient` recently enough that it could still be entered."""
    return db.scalar(select(LoginCode.id).where(LoginCode.recipient == recipient,
                                                LoginCode.expires_at > _now()).limit(1)) is not None


def forget(db: Session, recipient: str) -> None:
    """The recipient has logged in: their notes no longer count against them."""
    db.execute(delete(LoginCode).where(LoginCode.recipient == recipient).execution_options(synchronize_session=False))
    db.commit()


def start(db: Session, recipient: str, send, *, phone: bool = False) -> None:
    """Make a new code for `recipient` and deliver it with `send(code)`, which raises NotSent
    if it cannot."""
    note_id = reserve(db, recipient, phone=phone)
    code = f"{secrets.randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"
    db.execute(update(LoginCode).where(LoginCode.id == note_id).values(code_hash=_hash(recipient, code))
               .execution_options(synchronize_session=False))
    db.commit()
    try:
        send(code)
    except NotSent as exc:
        release(db, note_id)
        log.warning("Login code for %s was not sent (%s)", recipient, exc)
        what = "text message" if phone else "email"
        raise HTTPException(502, f"The {what} with your code could not be sent. Please try again in a moment.") from exc


def check(db: Session, recipient: str, code: str, *, phone: bool = False) -> None:
    """Accept `code` for `recipient`, or raise. A right code is used up."""
    wrong = HTTPException(400, "That code is not right, or it has expired. "
                               f"Check the newest {'text message' if phone else 'email'}, or ask for a new code.")
    too_many_tries = HTTPException(400, "Too many wrong tries. Please ask for a new code.")
    newest = db.execute(select(LoginCode.id, LoginCode.code_hash, LoginCode.expires_at)
                        .where(LoginCode.recipient == recipient).order_by(LoginCode.id.desc()).limit(1)).first()
    if newest is None or _now() >= newest.expires_at:
        raise wrong
    # Count the try before looking at the code, in one statement, so that tries made at the
    # same moment cannot each be counted as the fifth.
    counted = db.execute(update(LoginCode).where(LoginCode.id == newest.id, LoginCode.tries < MAX_TRIES)
                         .values(tries=LoginCode.tries + 1).execution_options(synchronize_session=False))
    db.commit()
    if counted.rowcount != 1:
        raise too_many_tries
    if not hmac.compare_digest(newest.code_hash, _hash(recipient, code)):
        tries = db.scalar(select(LoginCode.tries).where(LoginCode.id == newest.id))
        raise too_many_tries if tries is not None and tries >= MAX_TRIES else wrong
    # A code works once: of two requests with the right code, only one deletes the row.
    used = db.execute(delete(LoginCode).where(LoginCode.id == newest.id)
                      .execution_options(synchronize_session=False))
    db.commit()
    if used.rowcount != 1:
        raise wrong
