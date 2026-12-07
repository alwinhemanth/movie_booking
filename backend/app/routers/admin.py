"""Admin portal (replaces admin/pages/*.php)."""
import secrets
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contact, Login, Movie, MovieStatus, News, Show, ShowStatus, Theatre, UserType
from ..schemas import ScreenIn, ShowTimeIn, TheatreIn
from ..security import hash_password, require_admin
from ..services import clean_video_url, movie_out, news_out, theatre_detail_out, theatre_out
from ..uploads import save_image
from ..venue import add_screen, add_show_time, get_theatre, update_screen

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


# ---- Movies ---------------------------------------------------------------

@router.get("/movies")
def list_movies(db: Session = Depends(get_db)):
    stmt = select(Movie).where(Movie.status == MovieStatus.ACTIVE).order_by(Movie.movie_name, Movie.movie_id)
    return [movie_out(m) for m in db.scalars(stmt)]


@router.put("/movies/{movie_id}/poster")
def replace_poster(movie_id: int, image: UploadFile = File(...), db: Session = Depends(get_db)):
    """Upload a new poster for a movie (e.g. the official artwork in place of a generated card)."""
    movie = db.get(Movie, movie_id)
    if movie is None or movie.status != MovieStatus.ACTIVE:
        raise HTTPException(404, "Movie not found")
    movie.image = save_image(image, "images")
    db.commit()
    return movie_out(movie)


@router.put("/movies/{movie_id}/trailer")
def set_trailer(movie_id: int, video_url: str = Form("", max_length=200), db: Session = Depends(get_db)):
    """Set or change a movie's trailer link. An empty link clears it (the site then falls back to
    a YouTube search for the trailer)."""
    movie = db.get(Movie, movie_id)
    if movie is None or movie.status != MovieStatus.ACTIVE:
        raise HTTPException(404, "Movie not found")
    movie.video_url = clean_video_url(video_url)
    db.commit()
    return movie_out(movie)


@router.delete("/movies/{movie_id}")
def remove_movie(movie_id: int, db: Session = Depends(get_db)):
    """Hides the movie and stops its shows. Existing bookings are kept."""
    movie = db.get(Movie, movie_id)
    if movie is None or movie.status != MovieStatus.ACTIVE:
        raise HTTPException(404, "Movie not found")
    movie.status = MovieStatus.REMOVED
    for show in db.scalars(select(Show).where(Show.movie_id == movie_id)):
        show.status = ShowStatus.REMOVED
        show.r_status = 0
    db.commit()
    return {"message": "Movie removed"}


# ---- Theatres -------------------------------------------------------------

@router.get("/theatres")
def list_theatres(db: Session = Depends(get_db)):
    return [theatre_out(t) for t in db.scalars(select(Theatre).order_by(Theatre.name, Theatre.id))]


@router.get("/theatres/credentials")
def suggest_credentials(db: Session = Depends(get_db)):
    """A free username and a random password for a new theatre login (as add_theatre.php did)."""
    while True:
        username = f"USR{secrets.randbelow(900000) + 100000}"
        if not db.scalar(select(Login.id).where(Login.username == username)):
            break
    return {"username": username, "password": f"PWD{secrets.token_hex(4)}"}


@router.post("/theatres", status_code=201)
def create_theatre(data: TheatreIn, db: Session = Depends(get_db)):
    if db.scalar(select(Login.id).where(Login.username == data.username)):
        raise HTTPException(409, "That username is already taken")
    theatre = Theatre(**data.model_dump(exclude={"username", "password"}))
    db.add(theatre)
    db.flush()
    db.add(Login(user_id=theatre.id, username=data.username, password=hash_password(data.password),
                 user_type=UserType.THEATRE))
    db.commit()
    db.refresh(theatre)
    return theatre_detail_out(theatre)


@router.get("/theatres/{theatre_id}")
def theatre_detail(theatre_id: int, db: Session = Depends(get_db)):
    return theatre_detail_out(get_theatre(db, theatre_id))


@router.post("/theatres/{theatre_id}/screens", status_code=201)
def create_screen(theatre_id: int, data: ScreenIn, db: Session = Depends(get_db)):
    return add_screen(db, theatre_id, data)


@router.put("/screens/{screen_id}")
def edit_screen(screen_id: int, data: ScreenIn, db: Session = Depends(get_db)):
    return update_screen(db, screen_id, data)


@router.post("/screens/{screen_id}/show-times", status_code=201)
def create_show_time(screen_id: int, data: ShowTimeIn, db: Session = Depends(get_db)):
    return add_show_time(db, screen_id, data)


# ---- Upcoming movie news --------------------------------------------------

@router.get("/news")
def list_news(db: Session = Depends(get_db)):
    return [news_out(n) for n in db.scalars(select(News).order_by(News.news_date.desc(), News.news_id))]


@router.post("/news", status_code=201)
def create_news(
    name: str = Form(..., min_length=1, max_length=100),
    cast: str = Form(..., min_length=1, max_length=200),
    news_date: date = Form(...),
    description: str = Form(..., min_length=1, max_length=500),
    attachment: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    news = News(name=name.strip(), cast=cast.strip(), news_date=news_date, description=description.strip(),
                attachment=save_image(attachment, "news_images"))
    db.add(news)
    db.commit()
    return news_out(news)


@router.delete("/news/{news_id}")
def delete_news(news_id: int, db: Session = Depends(get_db)):
    news = db.get(News, news_id)
    if news is None:
        raise HTTPException(404, "News item not found")
    db.delete(news)
    db.commit()
    return {"message": "News removed"}


# ---- Contact messages -----------------------------------------------------

@router.get("/messages")
def list_messages(db: Session = Depends(get_db)):
    return [
        {"contact_id": c.contact_id, "name": c.name, "email": c.email, "mobile": c.mobile, "subject": c.subject}
        for c in db.scalars(select(Contact).order_by(Contact.contact_id.desc()))
    ]
