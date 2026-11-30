import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import MEDIA_DIR
from app.database import engine
from app.models import Booking, Movie, MovieStatus, Show, ShowStatus
from scripts.import_php_dump import DEFAULT_DUMP, import_dump
from scripts.seed_now_showing import DEFAULT_LIST, apply
from conftest import PNG


def test_now_showing_replaces_movies_and_is_repeatable(client):
    data = json.loads(DEFAULT_LIST.read_text(encoding="utf-8"))
    for m in data["movies"]:  # the test media dir is empty; stand-in posters
        (MEDIA_DIR / m["image"]).parent.mkdir(parents=True, exist_ok=True)
        (MEDIA_DIR / m["image"]).write_bytes(PNG)

    with Session(engine) as session:
        import_dump(DEFAULT_DUMP.read_text(encoding="utf-8"), session)
        legacy_bookings = len(session.scalars(select(Booking)).all())
        assert apply(data, session)
        assert apply(data, session) == []  # second run changes nothing

        active = {m.movie_name for m in session.scalars(select(Movie).where(Movie.status == MovieStatus.ACTIVE))}
        assert active == {m["movie_name"] for m in data["movies"]}
        live = session.scalars(select(Show).where(Show.status == ShowStatus.AVAILABLE)).all()
        assert len(live) == len(data["schedule"])
        assert len({s.st_id for s in live}) == len(live)  # one movie per slot
        assert len(session.scalars(select(Booking)).all()) == legacy_bookings  # history kept

    names = {m["movie_name"] for m in client.get("/api/movies").json()}
    assert "Sakhav" not in names and "Hail Mary" in names
    show = client.get("/api/movies").json()[0]
    detail = client.get(f"/api/movies/{show['movie_id']}").json()
    assert detail["theatres"] and detail["theatres"][0]["shows"]
