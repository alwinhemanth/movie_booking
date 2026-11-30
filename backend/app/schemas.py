"""Request bodies. Responses are plain dicts built in services.py."""
from datetime import date, time
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=100,
                                         pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{10,12}$")]


class LoginIn(BaseModel):
    username: Text
    password: str = Field(min_length=1)
    portal: Literal["customer", "admin", "theatre"] = "customer"


class RegisterIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50,
                                           pattern=r"^[A-Za-z .]+$")]
    email: Email
    phone: Phone
    age: int = Field(ge=1, le=120)
    gender: Literal["Male", "Female", "Other"]
    password: str = Field(min_length=7, max_length=72)


class ContactIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    email: Email
    mobile: Phone
    subject: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class BookingIn(BaseModel):
    show_id: int
    ticket_date: date
    seat_ids: list[int] = Field(min_length=1, max_length=10)
    otp: str


class TheatreIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    place: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    state: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    pin: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{6}$")]
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=100)]
    password: str = Field(min_length=6, max_length=72)


class SectionIn(BaseModel):
    """A price category of a screen, e.g. 3 rows of 14 Recliner seats at ₹700."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    price: int = Field(ge=1, le=100000)
    rows: int = Field(ge=1, le=26)
    seats_per_row: int = Field(ge=1, le=40)
    # Seat numbers followed by an aisle, e.g. [3, 10] -> gaps after seats 3 and 10.
    aisles: list[int] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _aisles_inside_row(self):
        if any(a < 1 or a >= self.seats_per_row for a in self.aisles):
            raise ValueError(f"aisles must be seat numbers between 1 and {self.seats_per_row - 1}")
        return self


class ScreenIn(BaseModel):
    screen_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=110)]
    # Listed from the back of the hall (usually the costliest) to the front.
    sections: list[SectionIn] = Field(min_length=1, max_length=8)


class ShowTimeIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    start_time: time


class ShowIn(BaseModel):
    movie_id: int
    show_time_ids: list[int] = Field(min_length=1)
    start_date: date


class ShowRunningIn(BaseModel):
    running: bool
