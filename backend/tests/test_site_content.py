"""Saving what the site shows into a file, and loading it into the empty database of a fresh
copy of the project (scripts/site_content.py)."""
import json

import pytest

from app.config import MEDIA_DIR
from app.database import Base, engine
from app.models import Booking, Login, Movie, Registration, Seat, Show, Theatre
from conftest import auth, book, first_day, register
from scripts import site_content
from scripts.site_content import DEFAULT_FILE, CannotDo, load, save
from test_login_codes import rows


def empty_the_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def login(client, username, password, portal):
    return client.post("/api/auth/login", json={"username": username, "password": password, "portal": portal})


@pytest.fixture()
def site(client, venue):
    """A site in use: the venue, a customer with a booking, and a movie that was taken down."""
    customer = register(client)
    day = first_day(client, venue["show_id"])
    assert book(client, customer, venue["show_id"], day, "A2").status_code == 201
    r = client.post("/api/theatre/movies", headers=auth(venue["theatre_token"]),
                    data={"movie_name": "Old One", "cast": "Somebody", "description": "No longer showing",
                          "release_date": "2020-01-01"},
                    files={"image": ("old.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, "image/png")})
    assert r.status_code == 201, r.text
    admin = login(client, "admin", "adminpass", "admin").json()["token"]
    assert client.delete(f"/api/admin/movies/{r.json()['movie_id']}", headers=auth(admin)).status_code in (200, 204)
    return {**venue, "day": day}


def test_a_saved_site_loads_into_an_empty_database_and_works(client, site, tmp_path):
    before = {"movies": client.get("/api/movies").json(),
              "movie": client.get(f"/api/movies/{site['movie_id']}").json(),
              "seats": client.get(f"/api/shows/{site['show_id']}/seats", params={"on": site["day"]}).json()}
    file = tmp_path / "content.json"
    saved = save(file)
    assert saved == {"tbl_theatre": 1, "tbl_movie": 1, "tbl_news": 0, "tbl_screens": 1, "tbl_seats": 5,
                     "tbl_show_time": 1, "tbl_shows": 1}

    empty_the_database()
    loaded = load(file)
    assert loaded == {**saved, "logins": 2}

    assert client.get("/api/movies").json() == before["movies"]  # same poster file, same trailer link
    assert before["movies"][0]["video_url"] == "https://www.youtube.com/watch?v=x"
    assert client.get(f"/api/movies/{site['movie_id']}").json() == before["movie"]
    # The same seats, all free again: bookings are not carried over.
    seats = client.get(f"/api/shows/{site['show_id']}/seats", params={"on": site["day"]}).json()
    free = json.loads(json.dumps(before["seats"]).replace('"sold": true', '"sold": false'))
    assert seats == free and rows(Booking) == []

    # A new customer can book, and new rows get IDs of their own.
    customer = register(client, "binu@example.com")
    assert book(client, customer, site["show_id"], site["day"], "A2").status_code == 201
    admin = login(client, "admin", "password", "admin")
    assert admin.status_code == 200, admin.text
    r = client.post("/api/admin/theatres", headers=auth(admin.json()["token"]), json={
        "name": "Sree", "address": "Road", "place": "Kollam", "state": "Kerala", "pin": "691001",
        "username": "sree", "password": "theatrepass"})
    assert r.status_code == 201 and r.json()["id"] == site["theatre_id"] + 1, r.text


def test_nothing_about_people_and_no_password_is_saved(client, site, tmp_path):
    file = tmp_path / "content.json"
    save(file)
    text = file.read_text(encoding="utf-8")
    assert "asha" not in text.lower() and "9876543210" not in text  # the customer
    assert "$2" not in text and "pass" not in text.lower()  # no password, hashed or not
    saved = json.loads(text)
    assert set(saved["tables"]) == {"tbl_theatre", "tbl_movie", "tbl_news", "tbl_screens", "tbl_seats", "tbl_show_time", "tbl_shows"}
    assert saved["theatre_logins"] == [{"theatre_id": site["theatre_id"], "username": "nadam"}]
    assert [m["movie_name"] for m in saved["tables"]["tbl_movie"]] == ["Godha"]  # not the one taken down


def test_loading_gives_the_admin_and_the_theatres_a_first_password(client, site, tmp_path):
    file = tmp_path / "content.json"
    save(file)
    empty_the_database()
    load(file)
    assert [(l.username, l.user_type) for l in rows(Login)] == [("admin", 0), ("nadam", 1)]
    assert rows(Registration) == []
    assert login(client, "admin", "password", "admin").status_code == 200
    assert login(client, "nadam", "password", "theatre").status_code == 200
    assert login(client, "admin", "adminpass", "admin").status_code == 401  # the old passwords did not travel
    assert login(client, "nadam", "theatrepass", "theatre").status_code == 401


def test_content_is_only_loaded_into_an_empty_database(client, site, tmp_path):
    file = tmp_path / "content.json"
    save(file)
    with pytest.raises(CannotDo) as refused:
        load(file)
    assert "already has data" in str(refused.value)
    assert len(rows(Theatre)) == 1 and len(rows(Registration)) == 1 and len(rows(Booking)) == 1


def test_an_image_that_is_missing_stops_the_load_before_anything_is_written(client, site, tmp_path):
    file = tmp_path / "content.json"
    save(file)
    poster = rows(Movie)[0].image
    empty_the_database()
    (MEDIA_DIR / poster).rename(MEDIA_DIR / "elsewhere.png")
    try:
        with pytest.raises(CannotDo) as refused:
            load(file)
        assert poster in "\n".join(refused.value.reasons)
        assert rows(Theatre) == [] and rows(Movie) == [] and rows(Login) == []
    finally:
        (MEDIA_DIR / "elsewhere.png").rename(MEDIA_DIR / poster)


def test_a_file_that_is_not_saved_content_is_refused(client, tmp_path):
    for text in ("not json", "[]", '{"tables": {"tbl_movie": [{"movie_id": "x"}]}}'):
        file = tmp_path / "bad.json"
        file.write_text(text, encoding="utf-8")
        with pytest.raises(CannotDo):
            load(file)
    with pytest.raises(CannotDo):
        load(tmp_path / "missing.json")
    assert rows(Movie) == [] and rows(Login) == []


def test_seats_taken_out_of_a_layout_are_not_saved(client, site, tmp_path):
    """They are kept in the database only for old bookings, which are not saved."""
    from sqlalchemy.orm import Session

    from app.models import REMOVED_SEAT
    with Session(engine) as s:
        s.get(Seat, min(seat.seat_id for seat in rows(Seat))).section_order = REMOVED_SEAT
        s.commit()
    assert save(tmp_path / "content.json")["tbl_seats"] == 4


def test_the_command_says_what_it_did(client, site, tmp_path, capsys):
    file = tmp_path / "content.json"
    assert site_content.main(["save", str(file)]) == 0
    assert "Commit it together with the images" in capsys.readouterr().out
    assert site_content.main(["load", str(file)]) == 1
    assert "Nothing was loaded." in capsys.readouterr().err
    empty_the_database()
    assert site_content.main(["load", str(file)]) == 0
    assert 'every login\'s password is "password"' in capsys.readouterr().out


def test_the_content_kept_in_the_repository_is_whole():
    """scripts/data/site_content.json is what a fresh copy of the project loads: it must hold
    together, and every image it names must be in backend/media."""
    if not DEFAULT_FILE.is_file():
        pytest.skip("no saved content in this copy")
    saved = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))
    tables = site_content._typed(saved["tables"])
    assert site_content._problems(tables) == []
    repository_media = DEFAULT_FILE.parents[2] / "media"
    assert [name for name in site_content._images(tables) if not (repository_media / name).is_file()] == []
    assert "tbl_registration" not in saved["tables"] and "tbl_login" not in saved["tables"]
