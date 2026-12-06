"""Login, registration and the current user (replaces process_login.php in all three portals,
process_registration.php and logout.php)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import emails, login_codes, mailer, oauth, phone_login
from ..config import today
from ..database import get_db
from ..models import (ROLE_BY_USER_TYPE, USER_TYPE_BY_ROLE, Login, OAuthIdentity, Registration, Theatre,
                      UserType, VerifiedEmail)
from ..schemas import (EmailCodeStartIn, EmailCodeVerifyIn, LoginIn, OAuthLoginIn, PhoneCodeStartIn,
                       PhoneCodeVerifyIn, RegisterIn)
from ..security import (NO_PASSWORD, Principal, create_token, current_principal, hash_password,
                        verify_password)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _display_name(db: Session, role: str, user_id: int) -> str:
    if role == "customer":
        user = db.get(Registration, user_id)
        return user.name if user else "Customer"
    if role == "theatre":
        theatre = db.get(Theatre, user_id)
        return theatre.name if theatre else "Theatre"
    return "Administrator"


def _session(db: Session, role: str, user_id: int) -> dict:
    return {
        "token": create_token(role, user_id),
        "role": role,
        "user_id": user_id,
        "name": _display_name(db, role, user_id),
    }


@router.post("/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    username = data.username.lower() if data.portal == "customer" else data.username
    account = db.scalar(select(Login).where(Login.username == username))
    if (
        account is None
        or not verify_password(data.password, account.password)
        or account.user_type != USER_TYPE_BY_ROLE[data.portal]
    ):
        raise HTTPException(401, "Login failed: wrong username or password")
    return _session(db, ROLE_BY_USER_TYPE[account.user_type], account.user_id)


@router.post("/register", status_code=201)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(Login).where(Login.username == data.email)):
        raise HTTPException(409, "An account with this email already exists")
    user = Registration(name=data.name, email=data.email, phone=data.phone, age=data.age, gender=data.gender)
    db.add(user)
    db.flush()
    db.add(Login(user_id=user.user_id, username=data.email, password=hash_password(data.password),
                 user_type=UserType.CUSTOMER))
    db.commit()
    return _session(db, "customer", user.user_id)


# ---- Signing in with an external account (Google by default) -----------------

@router.get("/providers")
def providers():
    """The external sign-in the login page should offer: none unless one is set up."""
    return oauth.public_info()


@router.post("/oauth/login")
def oauth_login(data: OAuthLoginIn, db: Session = Depends(get_db)):
    """Finish an OAuth 2.1 sign-in (see app/oauth.py) and log the customer in. The first
    sign-in with an external account creates the customer's account."""
    identity = oauth.sign_in(data.code, data.code_verifier, data.redirect_uri, data.nonce)
    known = select(OAuthIdentity).where(OAuthIdentity.issuer == identity.issuer,
                                        OAuthIdentity.subject == identity.subject)
    link = db.scalar(known)
    if link is None:
        try:
            link = _link_external_identity(db, identity)
        except IntegrityError:  # the same person finished signing in twice at once
            db.rollback()
            link = db.scalar(known)
            if link is None:
                raise HTTPException(409, _email_taken())
    return _session(db, "customer", link.user_id)


def _email_taken() -> str:
    how = "your password or a login code" if mailer.delivery() is not None else "your email and password"
    return f"An account with this email already exists. Log in with {how} instead."


def _new_customer(db: Session, email: str, name: str = "") -> int:
    """Add a customer whose email address has just been proven theirs (by a login code or by
    Google). Nothing else is known about them, so phone number, age and gender stay empty.
    The account has no password, and its login row keeps the address taken, so nobody can
    register it with a password later. The caller commits."""
    user = Registration(name=(name or email.split("@")[0])[:50], email=email, phone="", age=0, gender="")
    db.add(user)
    db.flush()
    db.add(Login(user_id=user.user_id, username=email, password=NO_PASSWORD, user_type=UserType.CUSTOMER))
    db.add(VerifiedEmail(user_id=user.user_id, email=email, verified_on=today()))
    return user.user_id


def _link_external_identity(db: Session, identity: oauth.Identity) -> OAuthIdentity:
    """Give a first-time external sign-in its customer account: a new one, or the existing
    account with the same email when that address is already known to be its owner's."""
    provider_name = oauth.provider().name
    if not identity.email or not identity.email_verified:
        raise HTTPException(403, f"Your {provider_name} account has no verified email address, "
                                 "so it can't be used to sign in here.")
    if len(identity.email) > 100:
        raise HTTPException(400, "That email address is too long for this site")

    login = db.scalar(select(Login).where(Login.username == identity.email))
    if login is None:
        user_id = _new_customer(db, identity.email, identity.name)
    else:
        # An account with a password nobody has backed up with proof of the address is never
        # joined just because the emails match: anyone could have registered that address.
        proven = login.user_type == UserType.CUSTOMER and (
            login.password == NO_PASSWORD or db.get(VerifiedEmail, login.user_id) is not None)
        if not proven:
            raise HTTPException(409, _email_taken())
        if db.scalar(select(OAuthIdentity.id).where(OAuthIdentity.user_id == login.user_id,
                                                    OAuthIdentity.issuer == identity.issuer)):
            raise HTTPException(409, f"This email address is already linked to a different {provider_name} account.")
        user_id = login.user_id
    link = OAuthIdentity(user_id=user_id, issuer=identity.issuer, subject=identity.subject,
                         email=identity.email, created_on=today())
    db.add(link)
    db.commit()
    return link


# ---- Logging in with a code sent by email -------------------------------------

@router.get("/email-code")
def email_code_info():
    """Whether the login page should offer a login code by email, and what to tell people."""
    return {"enabled": mailer.delivery() is not None, "digits": login_codes.CODE_DIGITS,
            "minutes": login_codes.CODE_MINUTES, "resend_seconds": login_codes.RESEND_SECONDS}


def _email_codes_on() -> None:
    if mailer.delivery() is None:
        raise HTTPException(404, "Logging in with an emailed code is not set up on this site")


@router.post("/email-code/start")
def email_code_start(data: EmailCodeStartIn, db: Session = Depends(get_db)):
    """Email a login code to the address. The answer is the same whether or not the address
    has an account."""
    _email_codes_on()

    def send(code: str) -> None:
        try:
            mailer.send(data.email, *emails.login_code(code, login_codes.CODE_MINUTES))
        except mailer.MailError as exc:
            raise login_codes.NotSent(str(exc)) from exc

    login_codes.start(db, data.email, send)
    return {"message": f"We sent a {login_codes.CODE_DIGITS}-digit code to {data.email}."}


@router.post("/email-code/verify")
def email_code_verify(data: EmailCodeVerifyIn, db: Session = Depends(get_db)):
    """Log in with the emailed code. The first login for an address without an account makes
    the customer's account."""
    _email_codes_on()
    login_codes.check(db, data.email, data.code)
    try:
        user_id, password_off = _customer_proven_by_code(db, data.email)
    except IntegrityError:  # the account was made by another sign-in at the same moment
        db.rollback()
        user_id, password_off = _customer_proven_by_code(db, data.email)
    session = _session(db, "customer", user_id)
    if password_off:
        session["notice"] = ("You logged in with a code sent to your email, so this account's old password "
                             "has been switched off. From now on, log in with a code.")
    return session


def _customer_proven_by_code(db: Session, email: str) -> tuple[int, bool]:
    """The customer account for an address whose owner has just proven it is theirs. Returns
    (user ID, whether a password was switched off)."""
    login = db.scalar(select(Login).where(Login.username == email))
    password_off = False
    if login is None:
        user_id = _new_customer(db, email)
    elif login.user_type != UserType.CUSTOMER:
        raise HTTPException(409, "This email address belongs to a theatre or admin login, "
                                 "so it can't be used to log in here.")
    else:
        user_id = login.user_id
        if db.get(VerifiedEmail, user_id) is None:
            # Nobody had shown the address was theirs when this account's password was set, so
            # the password proves nothing about who owns the account. The address now does.
            password_off = login.password != NO_PASSWORD
            login.password = NO_PASSWORD
            db.add(VerifiedEmail(user_id=user_id, email=email, verified_on=today()))
    db.commit()
    return user_id, password_off


# ---- Logging in with a phone number and an OTP by text ---------------------------

@router.get("/phone-code")
def phone_code_info():
    """Whether the login page should offer logging in with a phone number, and what to tell people."""
    return {"enabled": phone_login.delivery() is not None, "digits": login_codes.CODE_DIGITS,
            "minutes": login_codes.CODE_MINUTES, "resend_seconds": login_codes.RESEND_SECONDS,
            "country_code": phone_login.COUNTRY_CODE}


@router.post("/phone-code/start")
def phone_code_start(data: PhoneCodeStartIn, db: Session = Depends(get_db)):
    """Text an OTP to the number. The answer is the same whether or not the number has an account."""
    if phone_login.delivery() is None:
        raise HTTPException(404, "Logging in with a phone number is not set up on this site")
    phone = phone_login.normalise(data.phone)
    phone_login.start(db, phone)
    return {"message": f"We sent a {login_codes.CODE_DIGITS}-digit OTP to {phone_login.pretty(phone)}.",
            "phone": phone_login.pretty(phone)}


@router.post("/phone-code/verify")
def phone_code_verify(data: PhoneCodeVerifyIn, db: Session = Depends(get_db)):
    """Log in with the OTP. The first login for a number makes its customer account."""
    if phone_login.delivery() is None:
        raise HTTPException(404, "Logging in with a phone number is not set up on this site")
    phone = phone_login.normalise(data.phone)
    phone_login.check(db, phone, data.code)
    try:
        user_id = _customer_proven_by_phone(db, phone)
    except IntegrityError:  # the account was made by another login at the same moment
        db.rollback()
        user_id = _customer_proven_by_phone(db, phone)
    return _session(db, "customer", user_id)


def _customer_proven_by_phone(db: Session, phone: str) -> int:
    """The customer account that logs in with this phone number, made on its first login.

    The account is found by its login name, which is the number itself ("+91..."). It is a
    different thing from the contact number a customer types when registering with an email
    and a password: nobody checked that one, and several accounts may share it, so it never
    lets anybody in."""
    login = db.scalar(select(Login).where(Login.username == phone))
    if login is None:
        # Nothing but the number is known: the name says so, and can only be this plain.
        user = Registration(name=f"Guest {phone[-4:]}", email="", phone=phone_login.national(phone), age=0, gender="")
        db.add(user)
        db.flush()
        db.add(Login(user_id=user.user_id, username=phone, password=NO_PASSWORD, user_type=UserType.CUSTOMER))
        db.commit()
        return user.user_id
    if login.user_type != UserType.CUSTOMER:
        raise HTTPException(409, "This phone number belongs to a theatre or admin login, "
                                 "so it can't be used to log in here.")
    return login.user_id


@router.get("/me")
def me(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return {"role": principal.role, "user_id": principal.user_id,
            "name": _display_name(db, principal.role, principal.user_id)}
