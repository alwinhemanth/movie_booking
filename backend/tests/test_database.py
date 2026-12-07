"""Choosing the database (SQLite file or PostgreSQL) and copying the data from one to another.

These run on whichever database the tests use: the SQLite file by default, or PostgreSQL when
TEST_DATABASE_URL names one (see the README)."""
import secrets
from datetime import date, time

import pytest
from sqlalchemy import create_engine, make_url, select, text
from sqlalchemy.orm import Session

from app import config
from app.database import Base, create_database_if_missing, engine
from app.models import (Booking, BookingSeat, Login, LoginCode, Movie, Registration, Screen, Seat, Show, ShowTime,
                        Theatre, UserType)
from app.security import hash_password
from conftest import auth, register
from scripts import copy_database
from scripts.copy_database import CannotCopy, copy
from test_login_codes import rows


# ---- Which database -----------------------------------------------------------

def test_the_site_uses_a_sqlite_file_until_postgresql_is_set_up():
    assert config.database_url({}) == f"sqlite:///{config.SQLITE_FILE.as_posix()}"
    assert config.database_url({"POSTGRES_USER": "someone", "POSTGRES_DB": "films"}).startswith("sqlite:///")


def test_a_postgresql_password_switches_to_postgresql_with_sensible_defaults():
    url = make_url(config.database_url({"POSTGRES_PASSWORD": "secret"}))
    assert (url.drivername, url.username, url.host, url.port, url.database) == (
        "postgresql+pg8000", "postgres", "localhost", 5432, "booking")
    url = make_url(config.database_url({"POSTGRES_PASSWORD": "secret", "POSTGRES_USER": "films", "POSTGRES_HOST": "db.example.com",
                                        "POSTGRES_PORT": "6543", "POSTGRES_DB": "tickets"}))
    assert (url.username, url.host, url.port, url.database) == ("films", "db.example.com", 6543, "tickets")


@pytest.mark.parametrize("password", ["p@ss:w/rd#1", "100% sure?", " spaces kept ", "ünïcödé&=+"])
def test_a_password_can_have_any_characters(password):
    assert make_url(config.database_url({"POSTGRES_PASSWORD": password})).password == password


def test_database_url_wins_when_both_are_set():
    env = {"DATABASE_URL": " mysql+pymysql://u:p@host/db ", "POSTGRES_PASSWORD": "secret"}
    assert config.database_url(env) == "mysql+pymysql://u:p@host/db"


def test_a_missing_postgresql_database_is_made(client):
    if engine.dialect.name != "postgresql":
        assert create_database_if_missing() is False  # nothing to make: SQLite makes its own file
        return
    name = f"booking_made_{secrets.token_hex(4)}"
    url = engine.url.set(database=name).render_as_string(hide_password=False)
    try:
        assert create_database_if_missing(url) is True
        assert create_database_if_missing(url) is False  # it is there now
        made = create_engine(url)
        with made.connect() as connection:
            assert connection.scalar(text("SELECT current_database()")) == name
        made.dispose()
    finally:
        server = create_engine(engine.url.set(database="postgres"), isolation_level="AUTOCOMMIT")
        with server.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        server.dispose()


# ---- Copying from one database to another ---------------------------------------

@pytest.fixture()
def old(tmp_path):
    """Another database (a SQLite file) holding a small site, with IDs that do not start at 1.
    Returns its address."""
    url = f"sqlite:///{(tmp_path / 'old.db').as_posix()}"
    source = create_engine(url)
    Base.metadata.create_all(source)
    with Session(source) as s:
        s.add_all([
            Theatre(id=7, name="Nadam", address="Main Road", place="Adoor", state="Kerala", pin="691523"),
            Screen(screen_id=3, t_id=7, screen_name="Screen 1", seats=2, charge=100),
            Seat(seat_id=50, screen_id=3, section="Standard", section_order=0, price=100, row_label="A", row_index=0, number=1, col=1),
            Seat(seat_id=51, screen_id=3, section="Standard", section_order=0, price=100, row_label="A", row_index=0, number=2, col=2),
            ShowTime(st_id=9, screen_id=3, name="Second", start_time=time(21, 30)),
            Movie(movie_id=12, t_id=7, movie_name="Godha", cast="Tovino Thomas", description="Sports comedy — “wrestling”",
                  release_date=date(2026, 1, 1), image="images/godha.png", video_url="", status=0),
            Show(s_id=20, st_id=9, theatre_id=7, movie_id=12, start_date=date(2026, 1, 2), status=1, r_status=1),
            Registration(user_id=41, name="Asha", email="asha@example.com", phone="9876543210", age=25, gender="Female"),
            Login(id=30, user_id=0, username="admin", password=hash_password("adminpass"), user_type=UserType.ADMIN),
            Login(id=31, user_id=41, username="asha@example.com", password=hash_password("secret123"), user_type=UserType.CUSTOMER),
            Booking(book_id=60, ticket_id="TKT1", t_id=7, user_id=41, show_id=20, screen_id=3, no_seats=1, amount=100,
                    ticket_date=date(2026, 1, 3), booked_on=date(2026, 1, 2), status=1),
            BookingSeat(id=70, book_id=60, seat_id=50, show_id=20, ticket_date=date(2026, 1, 3), label="A1", price=100, active=1),
            BookingSeat(id=71, book_id=60, seat_id=51, show_id=20, ticket_date=date(2026, 1, 3), label="A2", price=100),
            LoginCode(id=5, recipient="+919876543210", code_hash="", created_at=1_800_000_000, expires_at=1_800_000_600, tries=2),
        ])
        s.flush()
        s.get(BookingSeat, 71).active = None  # a cancelled seat: empty, which must stay empty
        s.commit()
    source.dispose()
    return url


def test_everything_is_copied_as_it_was(client, old):
    copied = copy(old)
    assert copied["tbl_seats"] == 2 and copied["tbl_booking_seats"] == 2 and copied["tbl_login"] == 2
    assert sum(copied.values()) == 14

    with Session(engine) as s:
        movie = s.get(Movie, 12)
        assert (movie.movie_name, movie.description, movie.release_date) == ("Godha", "Sports comedy — “wrestling”", date(2026, 1, 1))
        assert s.get(ShowTime, 9).start_time == time(21, 30)
        assert [(b.id, b.active) for b in s.scalars(select(BookingSeat).order_by(BookingSeat.id))] == [(70, 1), (71, None)]
        code = s.get(LoginCode, 5)
        assert (code.recipient, code.created_at, code.tries) == ("+919876543210", 1_800_000_000, 2)
        assert s.get(Booking, 60).booked_on == date(2026, 1, 2)

    # The copied site works: its logins, and what they see.
    login = client.post("/api/auth/login", json={"username": "asha@example.com", "password": "secret123", "portal": "customer"})
    assert login.status_code == 200, login.text
    [booking] = client.get("/api/bookings", headers=auth(login.json()["token"])).json()
    assert booking["ticket_id"] == "TKT1"
    assert [m["movie_name"] for m in client.get("/api/movies").json()] == ["Godha"]


def test_new_rows_after_a_copy_get_ids_above_the_copied_ones(client, old):
    """PostgreSQL's ID counters start at 1 whatever was copied in, unless they are moved."""
    copy(old)
    new_customer = client.get("/api/auth/me", headers=auth(register(client, "binu@example.com"))).json()["user_id"]
    assert new_customer == 42
    admin = client.post("/api/auth/login", json={"username": "admin", "password": "adminpass", "portal": "admin"}).json()["token"]
    r = client.post("/api/admin/theatres", headers=auth(admin), json={
        "name": "Sree", "address": "Road", "place": "Kollam", "state": "Kerala", "pin": "691001",
        "username": "sree", "password": "theatrepass"})
    assert r.status_code == 201 and r.json()["id"] == 8, r.text
    r = client.post("/api/admin/theatres/8/screens", headers=auth(admin), json={
        "screen_name": "Screen 1", "sections": [{"name": "Standard", "price": 100, "rows": 1, "seats_per_row": 2}]})
    assert r.status_code == 201 and r.json()["screen_id"] == 4, r.text


def test_a_database_that_has_data_is_left_alone_unless_told_to_replace_it(client, old):
    register(client, "already@example.com")
    with pytest.raises(CannotCopy) as refused:
        copy(old)
    assert "--replace" in str(refused.value) and "tbl_registration" in str(refused.value)
    assert [u.email for u in rows(Registration)] == ["already@example.com"]

    copy(old, replace=True)
    assert [u.email for u in rows(Registration)] == ["asha@example.com"]
    assert [l.username for l in rows(Login)] == ["admin", "asha@example.com"]


def test_rows_a_strict_database_would_refuse_are_listed_and_nothing_is_copied(client, old):
    source = create_engine(old)
    with source.begin() as connection:  # SQLite keeps all of these without a word
        connection.execute(text("UPDATE tbl_theatre SET name = :name"), {"name": "N" * 101})
        connection.execute(text("UPDATE tbl_registration SET age = 'unknown'"))
        connection.execute(text("UPDATE tbl_booking_seats SET seat_id = 999 WHERE id = 71"))
    source.dispose()

    with pytest.raises(CannotCopy) as refused:
        copy(old)
    said = "\n".join(refused.value.reasons)
    assert "tbl_theatre, id=7: name has 101 characters, and 100 fit" in said
    assert "tbl_registration, user_id=41: age is not a whole number ('unknown')" in said
    assert "tbl_booking_seats, id=71: seat_id=999 points at a row of tbl_seats that does not exist" in said
    assert rows(Theatre) == [] and rows(Registration) == [] and rows(Seat) == []


def test_a_copy_that_does_not_match_the_source_is_not_kept(client, old, monkeypatch):
    """Everything is read back and compared before it is kept."""
    def spoil(db):
        db.execute(text("UPDATE tbl_movie SET movie_name = 'Godah'"))

    monkeypatch.setattr(copy_database, "sync_id_counters", spoil)
    with pytest.raises(CannotCopy) as refused:
        copy(old)
    assert "did not match the source" in str(refused.value) and "tbl_movie" in str(refused.value)
    assert rows(Movie) == [] and rows(Login) == []


def test_a_database_is_not_copied_onto_itself(client):
    with pytest.raises(CannotCopy) as refused:
        copy(engine.url.render_as_string(hide_password=False))
    assert "into itself" in str(refused.value)


def test_a_source_that_is_not_the_sites_database_is_refused(client, tmp_path):
    with pytest.raises(CannotCopy) as refused:
        copy(f"sqlite:///{(tmp_path / 'empty.db').as_posix()}")
    assert "none of the site's tables" in str(refused.value)


def test_a_source_from_an_older_version_of_the_site_is_copied(client, old):
    """Tables and columns added since are simply not there."""
    source = create_engine(old)
    with source.begin() as connection:
        connection.execute(text("DROP TABLE tbl_login_codes"))
        connection.execute(text("ALTER TABLE tbl_movie DROP COLUMN video_url"))
    source.dispose()
    copied = copy(old)
    assert copied["tbl_login_codes"] == 0 and copied["tbl_movie"] == 1
    assert rows(Movie)[0].video_url == ""


def test_the_command_reports_what_it_did_without_showing_a_password(client, old, capsys):
    assert copy_database.main(["--from", old]) == 0
    out = capsys.readouterr().out
    assert "Copied 14 rows." in out and "tbl_seats" in out
    if engine.url.password:
        assert engine.url.password not in out

    assert copy_database.main(["--from", old]) == 1  # a second time: the destination has data
    assert "Nothing was copied." in capsys.readouterr().err
    assert copy_database.main(["--from", old, "--replace"]) == 0
