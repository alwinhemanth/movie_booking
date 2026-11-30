"""Settings, read from environment variables (see README for the full list)."""
import os
import warnings
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent.parent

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


def now() -> datetime:
    return datetime.now(TIMEZONE)


def today() -> date:
    return now().date()


def current_time() -> time:
    return now().time().replace(tzinfo=None)
