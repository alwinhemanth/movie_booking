"""Shared queries and the JSON shapes the API returns."""
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import BOOKING_WINDOW_DAYS, current_time, today
from .models import Booking, BookingStatus, Movie, News, Screen, Show, ShowTime, Theatre
from .seating import layout_summary, seat_map


def fmt_time(value) -> str:
    return value.strftime("%H:%M")


def clean_video_url(value: str) -> str:
    """A trailer link as entered in a form: trimmed, empty allowed, otherwise http(s) only
    (so a javascript: or data: link can never end up in a page's href)."""
    value = value.strip()
    if value and not value.startswith(("https://", "http://")):
        raise HTTPException(422, "Trailer link must start with http:// or https://")
    return value


def movie_out(m: Movie) -> dict:
    return {
        "movie_id": m.movie_id,
        "movie_name": m.movie_name,
        "cast": m.cast,
        "description": m.description,
        "release_date": m.release_date.isoformat(),
        "image": m.image,
        "video_url": m.video_url,
        "status": m.status,
    }


def news_out(n: News) -> dict:
    return {
        "news_id": n.news_id,
        "name": n.name,
        "cast": n.cast,
        "news_date": n.news_date.isoformat(),
        "description": n.description,
        "attachment": n.attachment,
    }


def theatre_out(t: Theatre) -> dict:
    return {"id": t.id, "name": t.name, "address": t.address, "place": t.place, "state": t.state, "pin": t.pin}


def screen_out(s: Screen) -> dict:
    return {
        "screen_id": s.screen_id,
        "screen_name": s.screen_name,
        "seats": s.seats,
        "charge": s.charge,
        "sections": layout_summary(s),
        # Every seat, for the "View seat layout" preview in the admin and theatre portals.
        "layout": seat_map(s, set()),
        "show_times": [
            {"st_id": st.st_id, "name": st.name, "start_time": fmt_time(st.start_time)} for st in s.show_times
        ],
    }


def theatre_detail_out(t: Theatre) -> dict:
    return {**theatre_out(t), "screens": [screen_out(s) for s in t.screens]}


def show_out(s: Show) -> dict:
    st = s.show_time
    return {
        "show_id": s.s_id,
        "movie_id": s.movie_id,
        "movie_name": s.movie.movie_name,
        "screen_id": st.screen_id,
        "screen_name": st.screen.screen_name,
        "show_time_id": st.st_id,
        "show_name": st.name,
        "start_time": fmt_time(st.start_time),
        "start_date": s.start_date.isoformat(),
        "running": s.r_status == 1,
    }


def seats_booked(db: Session, show_id: int, on: date) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(Booking.no_seats), 0)).where(
            Booking.show_id == show_id,
            Booking.ticket_date == on,
            Booking.status == BookingStatus.CONFIRMED,
        )
    )
    return int(total or 0)


def bookable_dates(show: Show) -> list[date]:
    """Dates a show can be booked for: from its start date (or today), for BOOKING_WINDOW_DAYS days.
    Today is excluded once the show has started."""
    now_day = today()
    first = max(now_day, show.start_date)
    days = [first + timedelta(days=i) for i in range(BOOKING_WINDOW_DAYS)]
    if days[0] == now_day and show.show_time.start_time <= current_time():
        days = days[1:]
    return days


def booking_out(b: Booking) -> dict:
    show = b.show
    st = show.show_time
    return {
        "book_id": b.book_id,
        "ticket_id": b.ticket_id,
        "movie_id": show.movie_id,
        "movie_name": show.movie.movie_name,
        "movie_image": show.movie.image,
        "theatre_name": show.theatre.name,
        "theatre_place": show.theatre.place,
        "screen_name": st.screen.screen_name,
        "show_name": st.name,
        "start_time": fmt_time(st.start_time),
        "ticket_date": b.ticket_date.isoformat(),
        "booked_on": b.booked_on.isoformat(),
        "seats": b.no_seats,
        # Empty for bookings made before seat selection existed.
        "seat_labels": [s.label for s in b.booked_seats],
        "amount": b.amount,
        "status": "confirmed" if b.status == BookingStatus.CONFIRMED else "cancelled",
        "can_cancel": b.status == BookingStatus.CONFIRMED and b.ticket_date >= today(),
    }


def shows_in_theatre_query(theatre_id: int):
    """Shows on any screen of the theatre, ordered by screen then start time."""
    return (
        select(Show)
        .join(Show.show_time)
        .join(ShowTime.screen)
        .where(Screen.t_id == theatre_id)
        .order_by(Screen.screen_id, ShowTime.start_time, Show.s_id)
    )
