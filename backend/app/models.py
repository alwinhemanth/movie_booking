"""Database models.

Table and column names match the PHP project's db_movie schema so the legacy
data imports one-to-one. Foreign keys are added; passwords are bcrypt hashes.
"""
from datetime import date, time

from sqlalchemy import BigInteger, Date, ForeignKey, Integer, String, Time, UniqueConstraint, and_
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class UserType:
    """Values of tbl_login.user_type."""

    ADMIN = 0
    THEATRE = 1
    CUSTOMER = 2


ROLE_BY_USER_TYPE = {UserType.ADMIN: "admin", UserType.THEATRE: "theatre", UserType.CUSTOMER: "customer"}
USER_TYPE_BY_ROLE = {role: user_type for user_type, role in ROLE_BY_USER_TYPE.items()}


class MovieStatus:
    ACTIVE = 0
    REMOVED = 1


class ShowStatus:
    REMOVED = 0
    AVAILABLE = 1


class BookingStatus:
    CANCELLED = 0
    CONFIRMED = 1


class Theatre(Base):
    __tablename__ = "tbl_theatre"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    address: Mapped[str] = mapped_column(String(100))
    place: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(50))
    pin: Mapped[str] = mapped_column(String(10))

    screens: Mapped[list["Screen"]] = relationship(back_populates="theatre", order_by="Screen.screen_id")


class Login(Base):
    __tablename__ = "tbl_login"

    id: Mapped[int] = mapped_column(primary_key=True)
    # tbl_registration.user_id for customers, tbl_theatre.id for theatres, 0 for the admin.
    user_id: Mapped[int] = mapped_column(Integer)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    password: Mapped[str] = mapped_column(String(255))  # bcrypt hash
    user_type: Mapped[int] = mapped_column(Integer)


class Registration(Base):
    __tablename__ = "tbl_registration"

    user_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(15))
    age: Mapped[int] = mapped_column(Integer)
    gender: Mapped[str] = mapped_column(String(10))


class OAuthIdentity(Base):
    """A customer's account at an external sign-in provider (Google by default).

    OpenID Connect names a person by the provider (`issuer`) and that provider's ID for them
    (`subject`), which never changes; the email here is only a copy from the first sign-in."""

    __tablename__ = "tbl_oauth_identities"
    __table_args__ = (UniqueConstraint("issuer", "subject"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("tbl_registration.user_id"))
    issuer: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(100))
    created_on: Mapped[date] = mapped_column(Date)


class VerifiedEmail(Base):
    """A customer whose email address is known to be theirs: they logged in with a code that
    was emailed to it, or their account was made by signing in with Google.

    An account that was registered with a password has no row here until its owner proves the
    address, because registering does not check that the address is real."""

    __tablename__ = "tbl_verified_emails"

    user_id: Mapped[int] = mapped_column(ForeignKey("tbl_registration.user_id"), primary_key=True)
    email: Mapped[str] = mapped_column(String(100))
    verified_on: Mapped[date] = mapped_column(Date)


class LoginCode(Base):
    """A one-time login code that was sent to an email address or a phone number (see
    app/login_codes.py). Only a keyed hash of the code is kept; it is empty when the SMS
    service makes and checks the code itself, and the row then only counts how often codes
    are asked for. Times are seconds since 1970."""

    __tablename__ = "tbl_login_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    # An email address, or a phone number starting with "+". The column keeps its first name.
    recipient: Mapped[str] = mapped_column("email", String(100), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[int] = mapped_column(BigInteger)
    expires_at: Mapped[int] = mapped_column(BigInteger)
    tries: Mapped[int] = mapped_column(Integer, default=0)  # how many times a code was tried against it


class Screen(Base):
    __tablename__ = "tbl_screens"

    screen_id: Mapped[int] = mapped_column(primary_key=True)
    t_id: Mapped[int] = mapped_column(ForeignKey("tbl_theatre.id"))
    screen_name: Mapped[str] = mapped_column(String(110))
    seats: Mapped[int] = mapped_column(Integer)  # total seats in the layout
    charge: Mapped[int] = mapped_column(Integer)  # lowest seat price ("from ₹X")

    theatre: Mapped[Theatre] = relationship(back_populates="screens")
    show_times: Mapped[list["ShowTime"]] = relationship(back_populates="screen",
                                                          order_by="(ShowTime.start_time, ShowTime.st_id)")
    # The seats in the hall today. Seats that were removed from the layout are left out.
    seat_layout: Mapped[list["Seat"]] = relationship(
        primaryjoin=lambda: and_(Seat.screen_id == Screen.screen_id, Seat.section_order != REMOVED_SEAT),
        order_by=lambda: [Seat.row_index, Seat.col], viewonly=True)


# Seat.section_order of a seat that was taken out of its screen's layout. The row is kept
# because old bookings still point at it; it is never shown or sold again unless a later
# layout brings the same seat label back.
REMOVED_SEAT = -1


class Seat(Base):
    """One physical seat. Rows are numbered from the back (row_index 0) to the front;
    the front row is usually labelled A. `col` is the position in the row, counting aisle gaps.

    `section` and `price` are the seat's price category. `section_order` groups seats into
    blocks that are drawn one below the other, each centred: screens built from sections have
    one block per section, screens drawn in the layout designer have a single block (0)."""

    __tablename__ = "tbl_seats"
    __table_args__ = (UniqueConstraint("screen_id", "row_label", "number"),)

    seat_id: Mapped[int] = mapped_column(primary_key=True)
    screen_id: Mapped[int] = mapped_column(ForeignKey("tbl_screens.screen_id"))
    section: Mapped[str] = mapped_column(String(30))  # price category, e.g. "Recliner"
    section_order: Mapped[int] = mapped_column(Integer)
    price: Mapped[int] = mapped_column(Integer)
    row_label: Mapped[str] = mapped_column(String(2))
    row_index: Mapped[int] = mapped_column(Integer)
    number: Mapped[int] = mapped_column(Integer)
    col: Mapped[int] = mapped_column(Integer)

    @property
    def label(self) -> str:
        return f"{self.row_label}{self.number}"


class ShowTime(Base):
    __tablename__ = "tbl_show_time"

    st_id: Mapped[int] = mapped_column(primary_key=True)
    screen_id: Mapped[int] = mapped_column(ForeignKey("tbl_screens.screen_id"))
    name: Mapped[str] = mapped_column(String(40))  # Noon, Matinee, First, Second...
    start_time: Mapped[time] = mapped_column(Time)

    screen: Mapped[Screen] = relationship(back_populates="show_times")


class Movie(Base):
    __tablename__ = "tbl_movie"

    movie_id: Mapped[int] = mapped_column(primary_key=True)
    t_id: Mapped[int] = mapped_column(Integer)  # theatre that added it
    movie_name: Mapped[str] = mapped_column(String(100))
    cast: Mapped[str] = mapped_column(String(500))
    description: Mapped[str] = mapped_column("desc", String(1000))
    release_date: Mapped[date] = mapped_column(Date)
    image: Mapped[str] = mapped_column(String(200))
    video_url: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[int] = mapped_column(Integer, default=MovieStatus.ACTIVE)


class Show(Base):
    __tablename__ = "tbl_shows"

    s_id: Mapped[int] = mapped_column(primary_key=True)
    st_id: Mapped[int] = mapped_column(ForeignKey("tbl_show_time.st_id"))
    theatre_id: Mapped[int] = mapped_column(ForeignKey("tbl_theatre.id"))
    movie_id: Mapped[int] = mapped_column(ForeignKey("tbl_movie.movie_id"))
    start_date: Mapped[date] = mapped_column(Date)
    status: Mapped[int] = mapped_column(Integer, default=ShowStatus.AVAILABLE)
    r_status: Mapped[int] = mapped_column(Integer, default=0)  # 1 = currently running

    show_time: Mapped[ShowTime] = relationship()
    theatre: Mapped[Theatre] = relationship()
    movie: Mapped[Movie] = relationship()


class Booking(Base):
    __tablename__ = "tbl_bookings"

    book_id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(30), unique=True)
    t_id: Mapped[int] = mapped_column(ForeignKey("tbl_theatre.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("tbl_registration.user_id"))
    show_id: Mapped[int] = mapped_column(ForeignKey("tbl_shows.s_id"))
    screen_id: Mapped[int] = mapped_column(ForeignKey("tbl_screens.screen_id"))
    no_seats: Mapped[int] = mapped_column(Integer)
    amount: Mapped[int] = mapped_column(Integer)
    ticket_date: Mapped[date] = mapped_column(Date)  # date of the show
    booked_on: Mapped[date] = mapped_column("date", Date)  # date the booking was made
    status: Mapped[int] = mapped_column(Integer, default=BookingStatus.CONFIRMED)

    show: Mapped[Show] = relationship()
    user: Mapped[Registration] = relationship()
    booked_seats: Mapped[list["BookingSeat"]] = relationship(back_populates="booking",
                                                             order_by="BookingSeat.id")


class BookingSeat(Base):
    """A seat held by a booking for one show on one date.

    `active` is 1 while the booking stands and NULL once it is cancelled. The unique key
    includes it: databases treat NULLs as distinct, so a cancelled row no longer blocks the
    seat, while two live rows for the same seat, show and date are impossible."""

    __tablename__ = "tbl_booking_seats"
    __table_args__ = (UniqueConstraint("show_id", "ticket_date", "seat_id", "active"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("tbl_bookings.book_id"))
    seat_id: Mapped[int] = mapped_column(ForeignKey("tbl_seats.seat_id"))
    show_id: Mapped[int] = mapped_column(ForeignKey("tbl_shows.s_id"))
    ticket_date: Mapped[date] = mapped_column(Date)
    label: Mapped[str] = mapped_column(String(6))
    price: Mapped[int] = mapped_column(Integer)
    active: Mapped[int | None] = mapped_column(Integer, nullable=True, default=1)

    booking: Mapped[Booking] = relationship(back_populates="booked_seats")


class News(Base):
    __tablename__ = "tbl_news"

    news_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    cast: Mapped[str] = mapped_column(String(200))
    news_date: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(String(500))
    attachment: Mapped[str] = mapped_column(String(200))


class Contact(Base):
    __tablename__ = "tbl_contact"

    contact_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(100))
    mobile: Mapped[str] = mapped_column(String(15))
    subject: Mapped[str] = mapped_column(String(1000))
