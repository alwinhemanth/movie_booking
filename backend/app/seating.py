"""Seat layouts: building a screen's seats from price sections, and the seat map for a show."""
import math
from datetime import date

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import BookingSeat, Screen, Seat
from .schemas import SectionIn

ROW_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MAX_SEATS_PER_BOOKING = 10
MAX_DEFAULT_SEATS = 26 * 40  # 26 rows (A-Z) of at most 40 seats


def build_seats(screen_id: int, sections: list[SectionIn]) -> list[Seat]:
    """Seats for a screen. Sections are listed from the back of the hall to the front,
    so the last row of the last section is row A, nearest the screen."""
    total_rows = sum(s.rows for s in sections)
    if total_rows > len(ROW_LETTERS):
        raise HTTPException(422, f"A screen can have at most {len(ROW_LETTERS)} rows")
    names = [s.name.lower() for s in sections]
    if len(set(names)) != len(names):
        raise HTTPException(422, "Each section needs a different name")

    seats, row_index = [], 0
    for order, section in enumerate(sections):
        aisles = set(section.aisles)
        for _ in range(section.rows):
            label = ROW_LETTERS[total_rows - 1 - row_index]
            col = 0
            for number in range(1, section.seats_per_row + 1):
                col += 1
                seats.append(Seat(screen_id=screen_id, section=section.name, section_order=order,
                                  price=section.price, row_label=label, row_index=row_index,
                                  number=number, col=col))
                if number in aisles:
                    col += 1  # leave an empty column for the aisle
            row_index += 1
    return seats


def apply_layout(screen: Screen, seats: list[Seat]) -> None:
    screen.seats = len(seats)
    screen.charge = min(s.price for s in seats)


def default_seats(screen: Screen) -> list[Seat]:
    """A single-price layout for screens created before seat selection existed
    (they only have a seat count). Keeps the exact capacity: the front row is shortened."""
    total = min(max(screen.seats, 1), MAX_DEFAULT_SEATS)
    per_row = _default_row_width(total)
    rows = math.ceil(total / per_row)
    aisle = per_row // 2 if per_row >= 8 else None
    section = SectionIn(name="Standard", price=max(screen.charge, 1), rows=rows,
                        seats_per_row=per_row, aisles=[aisle] if aisle else [])
    seats = build_seats(screen.screen_id, [section])
    extra = len(seats) - total
    if extra > 0:
        # Shorten the front row (the last seats built) and centre what is left of it.
        seats = seats[:-extra]
        shift = extra // 2
        for seat in seats[-(per_row - extra):]:
            seat.col += shift
    return seats


def _default_row_width(total: int) -> int:
    """Seats per row for a legacy screen: near a comfortable width, preferring a width that
    divides the capacity exactly, else the one that leaves the front row fullest."""
    if total <= 12:
        return total
    target = 10 if total <= 60 else 14 if total <= 150 else 20
    candidates = [w for w in range(target - 4, target + 5) if math.ceil(total / w) <= len(ROW_LETTERS)]
    if not candidates:  # very large screens: as wide as needed to fit 26 rows
        return math.ceil(total / len(ROW_LETTERS))
    return max(candidates, key=lambda w: ((total % w or w) / w, -abs(w - target)))


def ensure_layouts(db: Session) -> int:
    """Give every screen without seats a default layout. Returns how many were created."""
    created = 0
    for screen in db.scalars(select(Screen)):
        if not screen.seat_layout:
            db.add_all(default_seats(screen))
            created += 1
    db.commit()
    return created


def taken_seat_ids(db: Session, show_id: int, on: date) -> set[int]:
    return set(db.scalars(
        select(BookingSeat.seat_id).where(BookingSeat.show_id == show_id, BookingSeat.ticket_date == on,
                                          BookingSeat.active == 1)
    ))


def seat_map(screen: Screen, taken: set[int]) -> list[dict]:
    """Sections (back to front) -> rows -> seats, with a sold flag per seat."""
    sections: dict[int, dict] = {}
    for seat in screen.seat_layout:
        section = sections.setdefault(seat.section_order, {"name": seat.section, "price": seat.price, "rows": []})
        if not section["rows"] or section["rows"][-1]["label"] != seat.row_label:
            section["rows"].append({"label": seat.row_label, "seats": []})
        section["rows"][-1]["seats"].append(
            {"seat_id": seat.seat_id, "number": seat.number, "col": seat.col, "sold": seat.seat_id in taken}
        )
    return [sections[k] for k in sorted(sections)]


def layout_summary(screen: Screen) -> list[dict]:
    """Per section: name, price, number of rows and seats (for the admin and theatre screens list)."""
    summary: dict[int, dict] = {}
    for seat in screen.seat_layout:
        entry = summary.setdefault(seat.section_order,
                                   {"name": seat.section, "price": seat.price, "rows": set(), "seats": 0})
        entry["rows"].add(seat.row_label)
        entry["seats"] += 1
    return [{**e, "rows": len(e["rows"])} for _, e in sorted(summary.items())]
