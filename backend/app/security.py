from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import SECRET_KEY, TOKEN_TTL_HOURS

_ALGORITHM = "HS256"
_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


# Stored as the password of an account that signs in through an external provider (see
# app/oauth.py). It is not a bcrypt hash, so no password matches it.
NO_PASSWORD = "!"


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("ascii"))
    except ValueError:  # not a bcrypt hash
        return False


def create_token(role: str, user_id: int) -> str:
    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_TTL_HOURS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=_ALGORITHM)


@dataclass(frozen=True)
class Principal:
    role: str  # "admin" | "theatre" | "customer"
    user_id: int  # registration id, theatre id, or 0 for admin


def current_principal(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in")
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=[_ALGORITHM])
        return Principal(role=payload["role"], user_id=int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please log in again")


def require_role(role: str):
    def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if principal.role != role:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this page")
        return principal

    return dependency


require_customer = require_role("customer")
require_admin = require_role("admin")
require_theatre = require_role("theatre")
