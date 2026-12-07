import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="booking-tests-"))
# The tests use a throwaway SQLite file. TEST_DATABASE_URL runs them on another database
# instead, for example a scratch PostgreSQL one (see the README). Every test empties the
# database it runs on, so never point this at real data.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{(_tmp / 'test.db').as_posix()}"
for _name in ("POSTGRES_PASSWORD", "POSTGRES_USER", "POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB"):
    os.environ.pop(_name, None)
os.environ["MEDIA_DIR"] = str(_tmp / "media")
os.environ["SECRET_KEY"] = "test-secret-key-that-is-at-least-32-bytes"
os.environ["FRONTEND_DIST"] = str(_tmp / "no-frontend")
os.environ["ENV_FILE"] = "none"  # never read a developer's backend/.env
# External sign-in points at a provider that does not exist; test_oauth.py wires in a fake one.
os.environ["OAUTH_ISSUER"] = "http://localhost:9100"
os.environ["OAUTH_PROVIDER_NAME"] = "Google"
os.environ["OAUTH_CLIENT_ID"] = "test-client-id"
os.environ["OAUTH_CLIENT_SECRET"] = "test-client-secret"
os.environ["OAUTH_REDIRECT_URIS"] = "http://localhost:5173/login/callback"
# Email points at a mail server that does not exist; test_login_codes.py catches the emails.
os.environ["SMTP_HOST"] = "localhost"
os.environ["SMTP_PORT"] = "9"
os.environ["SMTP_SECURITY"] = "none"
os.environ["SMTP_USERNAME"] = "tickets@example.com"
os.environ["SMTP_PASSWORD"] = "test-app-password"
os.environ["SMTP_FROM"] = ""
os.environ["SITE_NAME"] = "Movie Booking"
os.environ["EMAIL_CODES_IN_LOG"] = ""
# Phone login is off unless a test switches it on (test_phone_login.py stands in for Twilio).
os.environ["TWILIO_ACCOUNT_SID"] = ""
os.environ["TWILIO_AUTH_TOKEN"] = ""
os.environ["TWILIO_VERIFY_SERVICE_SID"] = ""
os.environ["TWILIO_VERIFY_URL"] = "https://verify.twilio.com/v2"
os.environ["SMS_CODES_IN_LOG"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_token(client):
    from sqlalchemy.orm import Session

    from app.models import Login, UserType
    from app.security import hash_password

    with Session(engine) as s:
        s.add(Login(user_id=0, username="admin", password=hash_password("adminpass"), user_type=UserType.ADMIN))
        s.commit()
    r = client.post("/api/auth/login", json={"username": "admin", "password": "adminpass", "portal": "admin"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture()
def venue(client, admin_token):
    """A theatre with one 5-seat screen, a 23:59 show time, a movie and a show from today.
    Layout: row B = Recliner B1-B2 at Rs 300; row A = Standard A1 | A2 A3 at Rs 100 (aisle after A1)."""
    r = client.post("/api/admin/theatres", headers=auth(admin_token), json={
        "name": "Nadam", "address": "Main Road", "place": "Adoor", "state": "Kerala", "pin": "691523",
        "username": "nadam", "password": "theatrepass",
    })
    assert r.status_code == 201, r.text
    theatre_id = r.json()["id"]

    r = client.post(f"/api/admin/theatres/{theatre_id}/screens", headers=auth(admin_token),
                    json={"screen_name": "Screen 1", "sections": [
                        {"name": "Recliner", "price": 300, "rows": 1, "seats_per_row": 2},
                        {"name": "Standard", "price": 100, "rows": 1, "seats_per_row": 3, "aisles": [1]},
                    ]})
    assert r.status_code == 201, r.text
    screen_id = r.json()["screen_id"]

    r = client.post(f"/api/admin/screens/{screen_id}/show-times", headers=auth(admin_token),
                    json={"name": "Second", "start_time": "23:59"})
    assert r.status_code == 201, r.text
    show_time_id = r.json()["show_times"][0]["st_id"]

    theatre_token = client.post("/api/auth/login", json={
        "username": "nadam", "password": "theatrepass", "portal": "theatre"}).json()["token"]

    r = client.post("/api/theatre/movies", headers=auth(theatre_token),
                    data={"movie_name": "Godha", "cast": "Tovino Thomas", "description": "Sports comedy",
                          "release_date": "2026-01-01", "video_url": "https://www.youtube.com/watch?v=x"},
                    files={"image": ("poster.png", PNG, "image/png")})
    assert r.status_code == 201, r.text
    movie_id = r.json()["movie_id"]

    from app.config import today
    r = client.post("/api/theatre/shows", headers=auth(theatre_token), json={
        "movie_id": movie_id, "show_time_ids": [show_time_id], "start_date": today().isoformat()})
    assert r.status_code == 201, r.text
    show_id = r.json()[0]["show_id"]

    return {"theatre_id": theatre_id, "screen_id": screen_id, "show_time_id": show_time_id,
            "movie_id": movie_id, "show_id": show_id, "theatre_token": theatre_token}


def first_day(client, show_id) -> str:
    return client.get(f"/api/shows/{show_id}").json()["dates"][0]["date"]


def seat_ids(client, show_id, day, *labels) -> list[int]:
    """Seat ids for labels like "A2" from the show's seat map."""
    sections = client.get(f"/api/shows/{show_id}/seats", params={"on": day}).json()["sections"]
    by_label = {f"{row['label']}{seat['number']}": seat["seat_id"]
                for section in sections for row in section["rows"] for seat in row["seats"]}
    return [by_label[label] for label in labels]


def sold_labels(client, show_id, day) -> set[str]:
    sections = client.get(f"/api/shows/{show_id}/seats", params={"on": day}).json()["sections"]
    return {f"{row['label']}{seat['number']}"
            for section in sections for row in section["rows"] for seat in row["seats"] if seat["sold"]}


def book(client, token, show_id, day, *labels, otp="123456"):
    return client.post("/api/bookings", headers=auth(token), json={
        "show_id": show_id, "ticket_date": day, "seat_ids": seat_ids(client, show_id, day, *labels), "otp": otp})


def register(client, email="asha@example.com") -> str:
    r = client.post("/api/auth/register", json={
        "name": "Asha", "email": email, "phone": "9876543210", "age": 25, "gender": "Female",
        "password": "secret123"})
    assert r.status_code == 201, r.text
    return r.json()["token"]
