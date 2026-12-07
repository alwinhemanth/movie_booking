"""Settings, read from environment variables (see README for the full list)."""
import os
import warnings
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from sqlalchemy import URL

BASE_DIR = Path(__file__).resolve().parent.parent

# Local settings and secrets can be kept in backend/.env (never committed; see .env.example).
# Real environment variables win over the file. ENV_FILE=none reads no file: the tests do this,
# so that they never use real accounts. (Not an empty value: PowerShell treats setting a
# variable to "" as removing it.)
ENV_FILE = os.getenv("ENV_FILE", str(BASE_DIR / ".env"))
if ENV_FILE and ENV_FILE.lower() != "none":
    load_dotenv(ENV_FILE)

SQLITE_FILE = BASE_DIR / "booking.db"


def database_url(env=os.environ) -> str:
    """Where the data is kept.

    - DATABASE_URL, when set, is used as it is.
    - Otherwise PostgreSQL, when POSTGRES_PASSWORD is set: the address is put together from the
      POSTGRES_* settings, so the password can be written as it is, whatever characters it has.
    - Otherwise a SQLite file next to the code: nothing to install, for trying the site out.
    """
    if env.get("DATABASE_URL", "").strip():
        return env["DATABASE_URL"].strip()
    if env.get("POSTGRES_PASSWORD"):
        return URL.create(
            "postgresql+pg8000",
            username=env.get("POSTGRES_USER", "").strip() or "postgres",
            password=env["POSTGRES_PASSWORD"],
            host=env.get("POSTGRES_HOST", "").strip() or "localhost",
            port=int(env.get("POSTGRES_PORT", "").strip() or 5432),
            database=env.get("POSTGRES_DB", "").strip() or "booking",
        ).render_as_string(hide_password=False)
    return f"sqlite:///{SQLITE_FILE.as_posix()}"


DATABASE_URL = database_url()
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

# Login codes by email for customers (app/login_codes.py), sent from an email account over SMTP
# (app/mailer.py). It is switched on by setting the account's username and password. The
# defaults suit Gmail, where the password is an "app password", not the account's own password.
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "starttls").strip().lower()  # "starttls" (port 587) or "ssl" (port 465)
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
if SMTP_HOST == "smtp.gmail.com":
    SMTP_PASSWORD = "".join(SMTP_PASSWORD.split())  # Google shows app passwords in groups of four
SMTP_FROM = os.getenv("SMTP_FROM", "").strip() or SMTP_USERNAME  # the address the emails come from
SITE_NAME = os.getenv("SITE_NAME", "Movie Booking").strip()  # how the emails name the site
# Development only: write the emails to the backend log instead of sending them.
EMAIL_CODES_IN_LOG = os.getenv("EMAIL_CODES_IN_LOG", "").strip().lower() in ("1", "true", "yes", "on")

# Logging in with a phone number (app/phone_login.py). The OTP is texted and checked by
# Twilio's Verify service, which is switched on by setting all three values: the account's SID
# and auth token, and the SID of a Verify service made in the Twilio console.
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_VERIFY_SERVICE_SID = os.getenv("TWILIO_VERIFY_SERVICE_SID", "").strip()
TWILIO_VERIFY_URL = os.getenv("TWILIO_VERIFY_URL", "https://verify.twilio.com/v2").strip()
# Development only: the site makes the OTP itself and writes it to the backend log instead of
# texting it.
SMS_CODES_IN_LOG = os.getenv("SMS_CODES_IN_LOG", "").strip().lower() in ("1", "true", "yes", "on")


def now() -> datetime:
    return datetime.now(TIMEZONE)


def today() -> date:
    return now().date()


def current_time() -> time:
    return now().time().replace(tzinfo=None)
