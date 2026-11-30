"""Login, registration and the current user (replaces process_login.php in all three portals,
process_registration.php and logout.php)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ROLE_BY_USER_TYPE, USER_TYPE_BY_ROLE, Login, Registration, Theatre, UserType
from ..schemas import LoginIn, RegisterIn
from ..security import Principal, create_token, current_principal, hash_password, verify_password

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


@router.get("/me")
def me(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return {"role": principal.role, "user_id": principal.user_id,
            "name": _display_name(db, principal.role, principal.user_id)}
