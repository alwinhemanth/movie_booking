"""Settings, read from environment variables (see README for the full list)."""
import os
import warnings
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Local settings and secrets can be kept in backend/.env (never committed; see .env.example).
# Real environment variables win over the file. ENV_FILE="" reads no file (the tests do this).
ENV_FILE = os.getenv("ENV_FILE", str(BASE_DIR / ".env"))
if ENV_FILE:
    load_dotenv(ENV_FILE)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'booking.db').as_posix()}")
MEDIA_DIR = Path(os.getenv("MEDIA_DIR", BASE_DIR / "media"))
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", BASE_DIR.parent / "frontend" / "dist"))

SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    SECRET_KEY = "dev-only-insecure-secret-change-me"
    warnings.warn("SECRET_KEY is not set; using an insecure development key.", stacklevel=1)

TOKEN_TTL_HOURS = int(os.getenv("TOKEN_TTL_HOURS", "12"))
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

# The payment step is a simulation, as in the PHP version: this OTP "approves" a payment.
DEMO_OTP = os.getenv("DEMO_OTP", "123456")

# How many days ahead (including the first open day) a show can be booked.
BOOKING_WINDOW_DAYS = int(os.getenv("BOOKING_WINDOW_DAYS", "5"))

TIMEZONE = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))

# "Sign in with Google" for customers: the OAuth 2.1 authorization code flow with PKCE, see
# app/oauth.py. It is switched on by setting the client ID and secret. Any OpenID Connect
# provider works; Google is the default.
OAUTH_ISSUER = os.getenv("OAUTH_ISSUER", "https://accounts.google.com").strip()
OAUTH_PROVIDER_NAME = os.getenv("OAUTH_PROVIDER_NAME", "Google").strip()
OAUTH_CLIENT_ID = os.getenv("OAUTH_CLIENT_ID", "").strip()
OAUTH_CLIENT_SECRET = os.getenv("OAUTH_CLIENT_SECRET", "").strip()
# The site's /login/callback page, at every address the site is opened from. The provider may
# send people back only to these, and each must also be registered with the provider, character
# for character.
OAUTH_REDIRECT_URIS = [
    u.strip() for u in os.getenv(
        "OAUTH_REDIRECT_URIS", "http://localhost:5173/login/callback,http://localhost:8000/login/callback",
    ).split(",") if u.strip()
]


def now() -> datetime:
    return datetime.now(TIMEZONE)


def today() -> date:
    return now().date()


def current_time() -> time:
    return now().time().replace(tzinfo=None)
