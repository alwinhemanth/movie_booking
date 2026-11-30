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
    for m in data["movies"] + data["upcoming"]:  # the test media dir is empty; stand-in posters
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

        # A trailer link changed in the admin portal survives a re-run.
        hail_mary = session.scalar(select(Movie).where(Movie.movie_name == "Hail Mary", Movie.status == MovieStatus.ACTIVE))
        hail_mary.video_url = "https://example.com/my-own-link"
        session.commit()
        assert apply(data, session) == []
        assert hail_mary.video_url == "https://example.com/my-own-link"
        hail_mary.video_url = next(m["video_url"] for m in data["movies"] if m["movie_name"] == "Hail Mary")
        session.commit()

    upcoming = client.get("/api/news").json()
    assert {n["name"] for n in upcoming} == {n["name"] for n in data["upcoming"]}
    assert [n["news_date"] for n in upcoming] == sorted(n["news_date"] for n in upcoming)  # soonest first
    assert "The Mummy" not in {n["name"] for n in upcoming}  # legacy 2017 entries replaced

    names = {m["movie_name"] for m in client.get("/api/movies").json()}
    assert "Sakhav" not in names and "Hail Mary" in names
    listed = client.get("/api/movies").json()
    for m in data["movies"]:  # trailer links come through, and only http(s) ones are listed
        site = next(x for x in listed if x["movie_name"] == m["movie_name"])
        assert site["video_url"] == m.get("video_url", "")
        assert site["video_url"] == "" or site["video_url"].startswith("https://www.youtube.com/watch?v=")

    movies = {m["movie_name"]: m["movie_id"] for m in listed}
    scheduled = {e["movie"] for e in data["schedule"]}
    for name, movie_id in movies.items():
        theatres = client.get(f"/api/movies/{movie_id}").json()["theatres"]
        # listed but unscheduled movies (e.g. not released yet) have no shows to book
        assert bool(theatres) == (name in scheduled), name
