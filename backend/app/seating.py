"""Seat layouts: building a screen's seats from price sections, and the seat map for a show."""
import math
from datetime import date

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import today
from .models import REMOVED_SEAT, BookingSeat, Screen, Seat
from .schemas import LayoutIn, ScreenIn, SectionIn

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


def seats_from_layout(screen_id: int, layout: LayoutIn) -> list[Seat]:
    """Seats for a screen drawn seat by seat. All of them go in one block (section_order 0), so
    their columns are positions across the whole hall."""
    return [
        Seat(screen_id=screen_id, section=layout.categories[seat.category].name, section_order=0,
             price=layout.categories[seat.category].price, row_label=row.label, row_index=row.index,
             number=seat.number, col=seat.col)
        for row in layout.rows for seat in row.seats
    ]


def seats_for(screen_id: int, data: ScreenIn) -> list[Seat]:
    if data.layout is not None:
        return seats_from_layout(screen_id, data.layout)
    return build_seats(screen_id, data.sections)


def apply_layout(screen: Screen, seats: list[Seat]) -> None:
    screen.seats = len(seats)
    screen.charge = min(s.price for s in seats)


def replace_layout(db: Session, screen: Screen, new_seats: list[Seat]) -> None:
    """Change a saved screen's seats to `new_seats`. A seat is the same seat when its label
    (row and number) is the same, so bookings stay with the label printed on the ticket.

    - Seats in both layouts are moved and repriced in place. Existing bookings keep their price.
    - A seat that is no longer there cannot go while it has a booking for today or later.
      Otherwise it is deleted, or kept as a removed seat if old bookings point at it.
    - New labels become new seats; a label that was removed earlier comes back as the same seat."""
    current = {(s.row_label, s.number): s
               for s in db.scalars(select(Seat).where(Seat.screen_id == screen.screen_id))}
    wanted = {(s.row_label, s.number): s for s in new_seats}

    leaving = [s for key, s in current.items() if key not in wanted and s.section_order != REMOVED_SEAT]
    if leaving:
        ids = [s.seat_id for s in leaving]
        booked = set(db.scalars(select(BookingSeat.seat_id).where(
            BookingSeat.seat_id.in_(ids), BookingSeat.active == 1, BookingSeat.ticket_date >= today())))
        if booked:
            labels = sorted((s.label for s in leaving if s.seat_id in booked), key=lambda x: (len(x), x))
            shown = ", ".join(labels[:12]) + (f" and {len(labels) - 12} more" if len(labels) > 12 else "")
            raise HTTPException(409, "These seats have upcoming bookings, so they can't be removed or "
                                     f"relabelled: {shown}")
        in_old_bookings = set(db.scalars(select(BookingSeat.seat_id).where(BookingSeat.seat_id.in_(ids))))
        for seat in leaving:
            if seat.seat_id in in_old_bookings:
                seat.section_order = REMOVED_SEAT
            else:
                db.delete(seat)

    for key, new in wanted.items():
        old = current.get(key)
        if old is None:
            db.add(new)
        else:
            old.section, old.section_order, old.price = new.section, new.section_order, new.price
            old.row_index, old.col = new.row_index, new.col
    apply_layout(screen, new_seats)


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
    """Blocks (back to front) -> rows -> seats, with a sold flag per seat.

    Each seat's `category` is the `key` of one of its block's `categories` (name and price);
    keys are the same across the blocks of one map. A row's `index` is its position from the
    back of the hall: a jump of more than one between rows is a walkway. A block's own `name`
    and `price` are those of its first seat."""
    keys: dict[tuple[str, int], int] = {}
    blocks: dict[int, dict] = {}
    for seat in screen.seat_layout:
        key = keys.setdefault((seat.section, seat.price), len(keys))
        block = blocks.setdefault(seat.section_order,
                                  {"name": seat.section, "price": seat.price, "categories": {}, "rows": []})
        block["categories"].setdefault(key, {"key": key, "name": seat.section, "price": seat.price})
        if not block["rows"] or block["rows"][-1]["label"] != seat.row_label:
            block["rows"].append({"label": seat.row_label, "index": seat.row_index, "seats": []})
        block["rows"][-1]["seats"].append({"seat_id": seat.seat_id, "number": seat.number, "col": seat.col,
                                           "category": key, "sold": seat.seat_id in taken})
    return [{**blocks[k], "categories": list(blocks[k]["categories"].values())} for k in sorted(blocks)]


def layout_summary(screen: Screen) -> list[dict]:
    """Per price category: name, price, number of rows and seats (for the admin and theatre
    screens list), from the back of the hall to the front."""
    summary: dict[tuple[str, int], dict] = {}
    for seat in sorted(screen.seat_layout, key=lambda s: (s.section_order, s.row_index, s.col)):
        entry = summary.setdefault((seat.section, seat.price),
                                   {"name": seat.section, "price": seat.price, "rows": set(), "seats": 0})
        entry["rows"].add(seat.row_label)
        entry["seats"] += 1
    return [{**e, "rows": len(e["rows"])} for e in summary.values()]
