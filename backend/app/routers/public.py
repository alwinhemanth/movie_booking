"""Pages anyone can see: index.php, movies_events.php, process_search.php, about.php,
booking.php (show info) and contact.php."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contact, Movie, MovieStatus, News, Show, ShowStatus, ShowTime
from ..schemas import ContactIn
from ..seating import MAX_SEATS_PER_BOOKING, seat_map, taken_seat_ids
from ..services import bookable_dates, fmt_time, movie_out, news_out, seats_booked

router = APIRouter(prefix="/api", tags=["public"])


@router.get("/movies")
def list_movies(q: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Movie).where(Movie.status == MovieStatus.ACTIVE).order_by(Movie.release_date.desc(), Movie.movie_id)
    if q and q.strip():
        stmt = stmt.where(Movie.movie_name.icontains(q.strip(), autoescape=True))
    return [movie_out(m) for m in db.scalars(stmt)]


@router.get("/movies/{movie_id}")
def get_movie(movie_id: int, db: Session = Depends(get_db)):
    movie = db.get(Movie, movie_id)
    if movie is None or movie.status != MovieStatus.ACTIVE:
        raise HTTPException(404, "Movie not found")

    shows = db.scalars(
        select(Show)
        .join(Show.show_time)
        .where(Show.movie_id == movie_id, Show.status == ShowStatus.AVAILABLE)
        .order_by(Show.theatre_id, ShowTime.start_time, Show.s_id)
    ).all()

    theatres: dict[int, dict] = {}
    for show in shows:
        entry = theatres.setdefault(
            show.theatre_id,
            {"id": show.theatre.id, "name": show.theatre.name, "place": show.theatre.place, "shows": []},
        )
        entry["shows"].append({
            "show_id": show.s_id,
            "name": show.show_time.name,
            "start_time": fmt_time(show.show_time.start_time),
            "screen_name": show.show_time.screen.screen_name,
        })
    return {**movie_out(movie), "theatres": list(theatres.values())}


@router.get("/news")
def list_news(db: Session = Depends(get_db)):
    return [news_out(n) for n in db.scalars(select(News).order_by(News.news_date, News.news_id))]


def available_show(db: Session, show_id: int) -> Show:
    show = db.get(Show, show_id)
    if show is None or show.status != ShowStatus.AVAILABLE or show.movie.status != MovieStatus.ACTIVE:
        raise HTTPException(404, "This show is no longer available")
    return show


@router.get("/shows/{show_id}")
def get_show(show_id: int, db: Session = Depends(get_db)):
    show = available_show(db, show_id)
    screen = show.show_time.screen
    siblings = db.scalars(
        select(Show).join(Show.show_time)
        .where(Show.movie_id == show.movie_id, Show.theatre_id == show.theatre_id,
               Show.status == ShowStatus.AVAILABLE)
        .order_by(ShowTime.start_time, Show.s_id)
    )
    prices = sorted({seat.price for seat in screen.seat_layout})
    return {
        "show_id": show.s_id,
        "movie": movie_out(show.movie),
        "theatre": {"id": show.theatre.id, "name": show.theatre.name, "place": show.theatre.place},
        "screen": {"screen_id": screen.screen_id, "screen_name": screen.screen_name, "seats": screen.seats},
        "prices": prices,
        "max_seats": MAX_SEATS_PER_BOOKING,
        "show_time": {"name": show.show_time.name, "start_time": fmt_time(show.show_time.start_time)},
        "other_shows": [
            {"show_id": s.s_id, "name": s.show_time.name, "start_time": fmt_time(s.show_time.start_time)}
            for s in siblings
        ],
        "dates": [
            {"date": d.isoformat(), "seats_left": max(screen.seats - seats_booked(db, show.s_id, d), 0)}
            for d in bookable_dates(show)
        ],
    }


@router.get("/shows/{show_id}/seats")
def get_seat_map(show_id: int, on: date, db: Session = Depends(get_db)):
    """The seat layout for a show on a date, with sold seats marked."""
    show = available_show(db, show_id)
    if on not in bookable_dates(show):
        raise HTTPException(400, "Bookings are not open for that date")
    return {"date": on.isoformat(),
            "sections": seat_map(show.show_time.screen, taken_seat_ids(db, show.s_id, on))}


@router.post("/contact", status_code=201)
def contact(data: ContactIn, db: Session = Depends(get_db)):
    db.add(Contact(**data.model_dump()))
    db.commit()
    return {"message": "Thanks! We'll get back to you soon."}
