"""Theatre portal (replaces theatre/pages/*.php). Every query is scoped to the logged-in theatre."""
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import today
from ..database import get_db
from ..models import Booking, BookingStatus, Movie, MovieStatus, Screen, Show, ShowStatus, ShowTime
from ..schemas import ScreenIn, ShowIn, ShowRunningIn, ShowTimeIn
from ..security import Principal, require_theatre
from ..services import clean_video_url, movie_out, show_out, shows_in_theatre_query, theatre_detail_out
from ..uploads import save_image
from ..venue import add_screen, add_show_time, get_theatre, update_screen

router = APIRouter(prefix="/api/theatre", tags=["theatre"])


def _own_show(db: Session, show_id: int, theatre_id: int) -> Show:
    show = db.get(Show, show_id)
    if show is None or show.show_time.screen.t_id != theatre_id or show.status != ShowStatus.AVAILABLE:
        raise HTTPException(404, "Show not found")
    return show


# ---- Theatre and screens --------------------------------------------------

@router.get("/me")
def my_theatre(p: Principal = Depends(require_theatre), db: Session = Depends(get_db)):
    return theatre_detail_out(get_theatre(db, p.user_id))


@router.post("/screens", status_code=201)
def create_screen(data: ScreenIn, p: Principal = Depends(require_theatre), db: Session = Depends(get_db)):
    return add_screen(db, p.user_id, data)


@router.put("/screens/{screen_id}")
def edit_screen(screen_id: int, data: ScreenIn, p: Principal = Depends(require_theatre),
                db: Session = Depends(get_db)):
    return update_screen(db, screen_id, data, theatre_id=p.user_id)


@router.post("/screens/{screen_id}/show-times", status_code=201)
def create_show_time(screen_id: int, data: ShowTimeIn, p: Principal = Depends(require_theatre),
                     db: Session = Depends(get_db)):
    return add_show_time(db, screen_id, data, theatre_id=p.user_id)


# ---- Movies ---------------------------------------------------------------

@router.get("/movies")
def list_movies(_: Principal = Depends(require_theatre), db: Session = Depends(get_db)):
    stmt = select(Movie).where(Movie.status == MovieStatus.ACTIVE).order_by(Movie.movie_name, Movie.movie_id)
    return [movie_out(m) for m in db.scalars(stmt)]


@router.post("/movies", status_code=201)
def create_movie(
    movie_name: str = Form(..., min_length=1, max_length=100),
    cast: str = Form(..., min_length=1, max_length=500),
    description: str = Form(..., min_length=1, max_length=1000),
    release_date: date = Form(...),
    video_url: str = Form("", max_length=200),
    image: UploadFile = File(...),
    p: Principal = Depends(require_theatre),
    db: Session = Depends(get_db),
):
    video_url = clean_video_url(video_url)
    movie = Movie(t_id=p.user_id, movie_name=movie_name.strip(), cast=cast.strip(),
                  description=description.strip(), release_date=release_date,
                  image=save_image(image, "images"), video_url=video_url, status=MovieStatus.ACTIVE)
    db.add(movie)
    db.commit()
    return movie_out(movie)


# ---- Shows ----------------------------------------------------------------

@router.get("/shows")
def list_shows(running: bool | None = None, p: Principal = Depends(require_theatre),
               db: Session = Depends(get_db)):
    stmt = shows_in_theatre_query(p.user_id).where(Show.status == ShowStatus.AVAILABLE)
    if running is not None:
        stmt = stmt.where(Show.r_status == (1 if running else 0))
    return [show_out(s) for s in db.scalars(stmt)]


@router.post("/shows", status_code=201)
def create_shows(data: ShowIn, p: Principal = Depends(require_theatre), db: Session = Depends(get_db)):
    movie = db.get(Movie, data.movie_id)
    if movie is None or movie.status != MovieStatus.ACTIVE:
        raise HTTPException(404, "Movie not found")
    if data.start_date < today():
        raise HTTPException(400, "Start date cannot be in the past")

    show_times = db.scalars(
        select(ShowTime).join(ShowTime.screen)
        .where(ShowTime.st_id.in_(set(data.show_time_ids)), Screen.t_id == p.user_id)
        .order_by(ShowTime.st_id)
    ).all()
    if len(show_times) != len(set(data.show_time_ids)):
        raise HTTPException(404, "One or more show times were not found in your theatre")

    shows = [Show(st_id=st.st_id, theatre_id=p.user_id, movie_id=movie.movie_id, start_date=data.start_date,
                  status=ShowStatus.AVAILABLE, r_status=0) for st in show_times]
    db.add_all(shows)
    db.commit()
    return [show_out(s) for s in shows]


@router.patch("/shows/{show_id}")
def set_running(show_id: int, data: ShowRunningIn, p: Principal = Depends(require_theatre),
                db: Session = Depends(get_db)):
    show = _own_show(db, show_id, p.user_id)
    show.r_status = 1 if data.running else 0
    db.commit()
    return show_out(show)


@router.delete("/shows/{show_id}")
def remove_show(show_id: int, p: Principal = Depends(require_theatre), db: Session = Depends(get_db)):
    show = _own_show(db, show_id, p.user_id)
    show.status = ShowStatus.REMOVED
    show.r_status = 0
    db.commit()
    return {"message": "Show removed"}


# ---- Tickets --------------------------------------------------------------

@router.get("/tickets")
def tickets(show_time_id: int, on: date | None = None, p: Principal = Depends(require_theatre),
            db: Session = Depends(get_db)):
    """Confirmed bookings for one show time of this theatre on a date (default today)."""
    show_time = db.get(ShowTime, show_time_id)
    if show_time is None or show_time.screen.t_id != p.user_id:
        raise HTTPException(404, "Show time not found")
    on = on or today()
    bookings = db.scalars(
        select(Booking).join(Booking.show)
        .where(Show.st_id == show_time_id, Booking.ticket_date == on, Booking.status == BookingStatus.CONFIRMED)
        .order_by(Booking.book_id)
    )
    return {
        "date": on.isoformat(),
        "screen_name": show_time.screen.screen_name,
        "show_name": show_time.name,
        "tickets": [
            {"ticket_id": b.ticket_id, "movie_name": b.show.movie.movie_name, "viewer_name": b.user.name,
             "phone": b.user.phone, "seats": b.no_seats,
             "seat_labels": [s.label for s in b.booked_seats]}
            for b in bookings
        ],
    }
