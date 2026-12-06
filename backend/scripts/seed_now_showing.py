"""Replace the movies on the site with the "now showing" list in scripts/data/now_showing.json.

    python -m scripts.seed_now_showing                  # uses scripts/data/now_showing.json
    python -m scripts.seed_now_showing other_list.json

- Active movies not in the list are removed the same way the admin "Remove" button does it
  (hidden, shows stopped, existing bookings kept).
- Listed movies are added if missing (matched by name), and their poster files must exist in
  media/. A listed "video_url" (trailer link) is filled in only where the movie has none, so a
  link changed in the admin portal is kept.
- Each schedule slot (theatre + screen + start time) gets a running show of its movie starting
  today. Any other movie's show in that slot is stopped.
- If the file has an "upcoming" list, the home page's upcoming movies become exactly that list
  (matched by name; their images must exist in media/ too).
Running it again with the same file changes nothing.
"""
import argparse
import json
import sys
from datetime import date, time
from pathlib import Path

from app.config import MEDIA_DIR, today  # `app` imported first: see app/__init__.py
from app.database import Base, engine
from app.models import Movie, MovieStatus, News, Screen, Show, ShowStatus, ShowTime, Theatre
from sqlalchemy import select
from sqlalchemy.orm import Session

DEFAULT_LIST = Path(__file__).resolve().parent / "data" / "now_showing.json"


def _slot(session: Session, theatre: str, screen: str, start_time: str) -> ShowTime:
    slot = session.scalar(
        select(ShowTime).join(ShowTime.screen).join(Screen.theatre)
        .where(Theatre.name == theatre, Screen.screen_name == screen,
               ShowTime.start_time == time.fromisoformat(start_time))
    )
    if slot is None:
        raise SystemExit(f"No show time {start_time} on {theatre} / {screen}")
    return slot


def apply(data: dict, session: Session) -> list[str]:
    log: list[str] = []
    wanted = {m["movie_name"]: m for m in data["movies"]}

    upcoming = {n["name"]: n for n in data.get("upcoming", [])}

    for name, image in [(m["movie_name"], m["image"]) for m in wanted.values()] + \
                       [(n["name"], n["image"]) for n in upcoming.values()]:
        if not (MEDIA_DIR / image).is_file():
            raise SystemExit(f"Poster missing for {name}: {MEDIA_DIR / image}")

    # 1. Remove movies that are no longer showing.
    for movie in session.scalars(select(Movie).where(Movie.status == MovieStatus.ACTIVE)):
        if movie.movie_name not in wanted:
            movie.status = MovieStatus.REMOVED
            for show in session.scalars(select(Show).where(Show.movie_id == movie.movie_id)):
                show.status, show.r_status = ShowStatus.REMOVED, 0
            log.append(f"removed  {movie.movie_name}")

    # 2. Add the listed movies.
    movies: dict[str, Movie] = {}
    for name, m in wanted.items():
        movie = session.scalar(select(Movie).where(Movie.movie_name == name, Movie.status == MovieStatus.ACTIVE))
        if movie is None:
            movie = Movie(t_id=0, movie_name=name, cast=m["cast"], description=m["description"],
                          release_date=date.fromisoformat(m["release_date"]), image=m["image"],
                          video_url=m.get("video_url", ""), status=MovieStatus.ACTIVE)
            session.add(movie)
            session.flush()
            log.append(f"added    {name}")
        elif m.get("video_url") and not movie.video_url:  # never overwrite a link set in the admin portal
            movie.video_url = m["video_url"]
            log.append(f"trailer  {name}")
        movies[name] = movie

    # 3. One running show per schedule slot.
    for entry in data["schedule"]:
        slot = _slot(session, entry["theatre"], entry["screen"], entry["start_time"])
        movie = movies[entry["movie"]]
        current = session.scalars(select(Show).where(Show.st_id == slot.st_id, Show.status == ShowStatus.AVAILABLE)).all()
        keep = next((s for s in current if s.movie_id == movie.movie_id), None)
        for show in current:
            if show is not keep:
                show.status, show.r_status = ShowStatus.REMOVED, 0
        if keep is None:
            session.add(Show(st_id=slot.st_id, theatre_id=slot.screen.t_id, movie_id=movie.movie_id,
                             start_date=today(), status=ShowStatus.AVAILABLE, r_status=1))
            log.append(f"show     {entry['movie']} at {entry['theatre']} {entry['screen']} {entry['start_time']}")

    # 4. Upcoming movies on the home page.
    if "upcoming" in data:
        for news in session.scalars(select(News)):
            if news.name not in upcoming:
                session.delete(news)
                log.append(f"unlisted {news.name} (upcoming)")
        have = set(session.scalars(select(News.name)))
        for name, n in upcoming.items():
            if name not in have:
                session.add(News(name=name, cast=n["cast"], news_date=date.fromisoformat(n["release_date"]),
                                 description=n["description"], attachment=n["image"]))
                log.append(f"upcoming {name}")
    session.commit()
    return log


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", nargs="?", type=Path, default=DEFAULT_LIST)
    args = parser.parse_args(argv)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        log = apply(json.loads(args.file.read_text(encoding="utf-8")), session)
    print("\n".join(log) if log else "Already up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
