"""Screens and show times, shared by the admin and theatre portals
(replaces save_screen.php, save_time.php and get_screen_dtls.php)."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Screen, ShowTime, Theatre
from .schemas import ScreenIn, ShowTimeIn
from .seating import apply_layout, replace_layout, seats_for
from .services import screen_out


def get_theatre(db: Session, theatre_id: int) -> Theatre:
    theatre = db.get(Theatre, theatre_id)
    if theatre is None:
        raise HTTPException(404, "Theatre not found")
    return theatre


def add_screen(db: Session, theatre_id: int, data: ScreenIn) -> dict:
    get_theatre(db, theatre_id)
    screen = Screen(t_id=theatre_id, screen_name=data.screen_name, seats=0, charge=0)
    db.add(screen)
    db.flush()
    seats = seats_for(screen.screen_id, data)
    apply_layout(screen, seats)
    db.add_all(seats)
    db.commit()
    db.refresh(screen)
    return screen_out(screen)


def update_screen(db: Session, screen_id: int, data: ScreenIn, theatre_id: int | None = None) -> dict:
    """Rename a screen and change its seat layout (see seating.replace_layout for what happens
    to seats with bookings). With theatre_id, the screen must belong to that theatre."""
    # Row lock: on MySQL this makes a booking for the screen wait until the new layout is saved.
    screen = db.scalars(select(Screen).where(Screen.screen_id == screen_id).with_for_update()).one_or_none()
    if screen is None or (theatre_id is not None and screen.t_id != theatre_id):
        raise HTTPException(404, "Screen not found")
    screen.screen_name = data.screen_name
    replace_layout(db, screen, seats_for(screen_id, data))
    db.commit()
    db.expire(screen)  # reload the seats
    return screen_out(screen)


def add_show_time(db: Session, screen_id: int, data: ShowTimeIn, theatre_id: int | None = None) -> dict:
    """Add a show time to a screen. With theatre_id, the screen must belong to that theatre."""
    screen = db.get(Screen, screen_id)
    if screen is None or (theatre_id is not None and screen.t_id != theatre_id):
        raise HTTPException(404, "Screen not found")
    if any(st.start_time == data.start_time for st in screen.show_times):
        raise HTTPException(409, "This screen already has a show at that time")
    db.add(ShowTime(screen_id=screen_id, name=data.name, start_time=data.start_time))
    db.commit()
    db.refresh(screen)
    return screen_out(screen)
