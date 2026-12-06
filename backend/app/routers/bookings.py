"""Customer bookings (replaces process_booking.php, bank.php, complete_payment.php,
profile.php, paymentreceipt.php and cancel.php)."""
import secrets
import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import DEMO_OTP, today
from ..database import get_db
from ..models import REMOVED_SEAT, Booking, BookingSeat, BookingStatus, Screen, Seat
from ..schemas import BookingIn
from ..seating import taken_seat_ids
from ..security import Principal, require_customer
from ..services import bookable_dates, booking_out
from .public import available_show

router = APIRouter(prefix="/api/bookings", tags=["bookings"])

# Serialises seat checks within this process; on MySQL the row lock below also covers
# several processes. Prevents two requests from both taking the last seats.
_seat_lock = threading.Lock()


def _new_ticket_id(db: Session) -> str:
    while True:
        ticket_id = f"BKID{secrets.randbelow(9_000_000) + 1_000_000}"
        if not db.scalar(select(Booking.book_id).where(Booking.ticket_id == ticket_id)):
            return ticket_id


def _own_booking(db: Session, book_id: int, principal: Principal) -> Booking:
    booking = db.get(Booking, book_id)
    if booking is None or booking.user_id != principal.user_id:
        raise HTTPException(404, "Booking not found")
    return booking


@router.post("", status_code=201)
def create_booking(data: BookingIn, principal: Principal = Depends(require_customer),
                   db: Session = Depends(get_db)):
    show = available_show(db, data.show_id)
    if data.ticket_date not in bookable_dates(show):
        raise HTTPException(400, "Bookings are not open for that date")

    seat_ids = set(data.seat_ids)
    screen_id = show.show_time.screen_id
    seats = db.scalars(
        select(Seat).where(Seat.seat_id.in_(seat_ids), Seat.screen_id == screen_id,
                           Seat.section_order != REMOVED_SEAT)  # not a seat taken out of the layout
        .order_by(Seat.row_index, Seat.col)
    ).all()
    if len(seats) != len(seat_ids):
        raise HTTPException(400, "Some of the chosen seats are not in this screen")
    if data.otp.strip() != DEMO_OTP:
        raise HTTPException(402, "Payment failed: the OTP is incorrect")

    with _seat_lock:
        # Row lock on the screen serialises bookings for it on MySQL; the unique key on
        # tbl_booking_seats is the final guard against selling a seat twice.
        db.scalars(select(Screen).where(Screen.screen_id == screen_id).with_for_update()).one()
        clash = seat_ids & taken_seat_ids(db, show.s_id, data.ticket_date)
        if clash:
            db.rollback()
            raise _seats_taken([s.label for s in seats if s.seat_id in clash])

        booking = Booking(
            ticket_id=_new_ticket_id(db),
            t_id=show.theatre_id,
            user_id=principal.user_id,
            show_id=show.s_id,
            screen_id=screen_id,
            no_seats=len(seats),
            amount=sum(s.price for s in seats),  # priced on the server, never taken from the browser
            ticket_date=data.ticket_date,
            booked_on=today(),
            status=BookingStatus.CONFIRMED,
        )
        db.add(booking)
        db.flush()
        db.add_all(BookingSeat(book_id=booking.book_id, seat_id=s.seat_id, show_id=show.s_id,
                               ticket_date=data.ticket_date, label=s.label, price=s.price, active=1)
                   for s in seats)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise _seats_taken([])
    db.refresh(booking)
    return booking_out(booking)


def _seats_taken(labels: list[str]) -> HTTPException:
    if len(labels) == 1:
        which = f"Seat {labels[0]} was"
    elif labels:
        which = f"Seats {', '.join(labels)} were"
    else:
        which = "Some of these seats were"
    return HTTPException(409, f"{which} just booked by someone else. Please choose again.")


@router.get("")
def my_bookings(principal: Principal = Depends(require_customer), db: Session = Depends(get_db)):
    bookings = db.scalars(
        select(Booking).where(Booking.user_id == principal.user_id)
        .order_by(Booking.ticket_date.desc(), Booking.book_id.desc())
    )
    return [booking_out(b) for b in bookings]


@router.get("/{book_id}")
def get_booking(book_id: int, principal: Principal = Depends(require_customer), db: Session = Depends(get_db)):
    return booking_out(_own_booking(db, book_id, principal))


@router.post("/{book_id}/cancel")
def cancel_booking(book_id: int, principal: Principal = Depends(require_customer),
                   db: Session = Depends(get_db)):
    booking = _own_booking(db, book_id, principal)
    if booking.status != BookingStatus.CONFIRMED:
        raise HTTPException(400, "This booking is already cancelled")
    if booking.ticket_date < today():
        raise HTTPException(400, "Past bookings cannot be cancelled")
    booking.status = BookingStatus.CANCELLED
    for seat in booking.booked_seats:
        seat.active = None  # releases the seat (see BookingSeat)
    db.commit()
    return booking_out(booking)
