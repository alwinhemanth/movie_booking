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


class OAuthLoginIn(BaseModel):
    """What the /login/callback page sends to finish signing in with an external provider:
    the one-time code from the provider and the values this browser tab made before it left."""

    code: str = Field(min_length=1, max_length=4096)
    # The PKCE code verifier (RFC 7636): 43 to 128 characters from A-Z a-z 0-9 - . _ ~
    code_verifier: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._~-]{43,128}$")]
    redirect_uri: str = Field(min_length=1, max_length=300)
    nonce: str = Field(min_length=16, max_length=255)


class EmailCodeStartIn(BaseModel):
    email: Email


class EmailCodeVerifyIn(BaseModel):
    email: Email
    code: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{6}$")]


PhoneAsTyped = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class PhoneCodeStartIn(BaseModel):
    phone: PhoneAsTyped  # checked and tidied by phone_login.normalise


class PhoneCodeVerifyIn(BaseModel):
    phone: PhoneAsTyped
    code: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{6}$")]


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


class CategoryIn(BaseModel):
    """A price category of a free-form layout, e.g. Recliner at ₹400."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    price: int = Field(ge=1, le=100000)


class LayoutSeatIn(BaseModel):
    number: int = Field(ge=1, le=99)  # the seat's number in its row, as printed on the ticket
    col: int = Field(ge=1, le=60)  # position across the hall; unused columns are aisles and gaps
    category: int = Field(ge=0)  # index into LayoutIn.categories


class LayoutRowIn(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9]{1,2}$")]
    index: int = Field(ge=0, le=59)  # position from the back of the hall; skipped numbers are walkways
    seats: list[LayoutSeatIn] = Field(min_length=1, max_length=60)


MAX_LAYOUT_SEATS = 1500


class LayoutIn(BaseModel):
    """A screen drawn seat by seat: any shape, with a price category per seat.
    Rows are listed from the back of the hall to the front."""

    categories: list[CategoryIn] = Field(min_length=1, max_length=8)
    rows: list[LayoutRowIn] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def _consistent(self):
        names = [c.name.casefold() for c in self.categories]
        if len(set(names)) != len(names):
            raise ValueError("each price category needs a different name")
        labels = [r.label for r in self.rows]
        if len(set(labels)) != len(labels):
            repeated = sorted({label for label in labels if labels.count(label) > 1})
            raise ValueError(f"row labels must be different (repeated: {', '.join(repeated)})")
        if any(a.index >= b.index for a, b in zip(self.rows, self.rows[1:])):
            raise ValueError("rows must be listed from the back of the hall to the front")
        for row in self.rows:
            if len({s.number for s in row.seats}) != len(row.seats):
                raise ValueError(f"row {row.label} has two seats with the same number")
            if len({s.col for s in row.seats}) != len(row.seats):
                raise ValueError(f"row {row.label} has two seats in the same position")
            if any(s.category >= len(self.categories) for s in row.seats):
                raise ValueError(f"row {row.label} has a seat in a price category that is not listed")
        if sum(len(r.seats) for r in self.rows) > MAX_LAYOUT_SEATS:
            raise ValueError(f"a screen can have at most {MAX_LAYOUT_SEATS} seats")
        return self


class ScreenIn(BaseModel):
    """A screen's name and seats, given either as `sections` (regular blocks of rows) or as a
    free-form `layout`."""

    screen_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=110)]
    # Listed from the back of the hall (usually the costliest) to the front.
    sections: list[SectionIn] | None = Field(default=None, min_length=1, max_length=8)
    layout: LayoutIn | None = None

    @model_validator(mode="after")
    def _one_kind_of_layout(self):
        if (self.sections is None) == (self.layout is None):
            raise ValueError("give either sections or a layout")
        return self


class ShowTimeIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    start_time: time


class ShowIn(BaseModel):
    movie_id: int
    show_time_ids: list[int] = Field(min_length=1)
    start_date: date


class ShowRunningIn(BaseModel):
    running: bool
