import pytest
from pydantic import ValidationError

from app.models import Screen
from app.schemas import SectionIn
from app.seating import build_seats, default_seats


def test_rows_are_lettered_from_the_front_and_aisles_leave_gaps():
    seats = build_seats(1, [
        SectionIn(name="Recliner", price=700, rows=1, seats_per_row=4, aisles=[2]),
        SectionIn(name="Premium", price=280, rows=2, seats_per_row=3),
    ])
    rows = {}
    for s in seats:
        rows.setdefault(s.row_label, []).append((s.number, s.col, s.price))
    assert list(rows) == ["C", "B", "A"]  # back row first; A is nearest the screen
    assert rows["C"] == [(1, 1, 700), (2, 2, 700), (3, 4, 700), (4, 5, 700)]
    assert rows["A"] == [(1, 1, 280), (2, 2, 280), (3, 3, 280)]


def test_invalid_layouts_are_rejected():
    with pytest.raises(ValidationError):
        SectionIn(name="X", price=100, rows=1, seats_per_row=5, aisles=[5])
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        build_seats(1, [SectionIn(name="X", price=1, rows=20, seats_per_row=5),
                        SectionIn(name="Y", price=1, rows=7, seats_per_row=5)])  # 27 rows
    with pytest.raises(HTTPException):
        build_seats(1, [SectionIn(name="Gold", price=1, rows=1, seats_per_row=5),
                        SectionIn(name="gold", price=2, rows=1, seats_per_row=5)])


@pytest.mark.parametrize("capacity", [1, 7, 34, 100, 150, 151, 400, 1000])
def test_default_layout_keeps_the_legacy_capacity_and_price(capacity):
    seats = default_seats(Screen(screen_id=1, screen_name="Old", seats=capacity, charge=70))
    assert len(seats) == capacity
    assert {s.price for s in seats} == {70}
    assert len({s.row_label for s in seats}) <= 26
