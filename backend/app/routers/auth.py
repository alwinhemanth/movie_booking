"""Login, registration and the current user (replaces process_login.php in all three portals,
process_registration.php and logout.php)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import oauth
from ..config import today
from ..database import get_db
from ..models import (ROLE_BY_USER_TYPE, USER_TYPE_BY_ROLE, Login, OAuthIdentity, Registration, Theatre,
                      UserType)
from ..schemas import LoginIn, OAuthLoginIn, RegisterIn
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
            link = _new_external_customer(db, identity)
        except IntegrityError:  # the same person finished signing in twice at once
            db.rollback()
            link = db.scalar(known)
            if link is None:
                raise HTTPException(409, _EMAIL_TAKEN)
    return _session(db, "customer", link.user_id)


_EMAIL_TAKEN = "An account with this email already exists. Log in with your email and password instead."


def _new_external_customer(db: Session, identity: oauth.Identity) -> OAuthIdentity:
    provider_name = oauth.provider().name
    if not identity.email or not identity.email_verified:
        raise HTTPException(403, f"Your {provider_name} account has no verified email address, "
                                 "so it can't be used to sign in here.")
    if len(identity.email) > 100:
        raise HTTPException(400, "That email address is too long for this site")
    # An existing account is never joined to an external one just because the emails match:
    # nobody proved they own the address when that account was made.
    if db.scalar(select(Login.id).where(Login.username == identity.email)):
        raise HTTPException(409, _EMAIL_TAKEN)

    # The provider does not share a phone number, age or gender, so those stay empty.
    user = Registration(name=(identity.name or identity.email.split("@")[0])[:50], email=identity.email,
                        phone="", age=0, gender="")
    db.add(user)
    db.flush()
    # The login row keeps the email taken, so nobody can register it with a password later.
    db.add(Login(user_id=user.user_id, username=identity.email, password=NO_PASSWORD,
                 user_type=UserType.CUSTOMER))
    link = OAuthIdentity(user_id=user.user_id, issuer=identity.issuer, subject=identity.subject,
                         email=identity.email, created_on=today())
    db.add(link)
    db.commit()
    return link


@router.get("/me")
def me(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return {"role": principal.role, "user_id": principal.user_id,
            "name": _display_name(db, principal.role, principal.user_id)}
