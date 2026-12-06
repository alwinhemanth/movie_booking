"""Free-form seat layouts (the layout designer) and editing a saved screen."""
import pytest
from pydantic import ValidationError

from app.schemas import LayoutIn, ScreenIn
from conftest import auth, book, first_day, register, seat_ids, sold_labels

SIDE, CENTRE = 0, 1


def layout(rows: dict[str, tuple[int, list[tuple[int, int, int]]]], categories=(("Side", 100), ("Centre", 250))):
    """rows: label -> (index from the back, [(number, col, category), ...])."""
    return {
        "categories": [{"name": n, "price": p} for n, p in categories],
        "rows": [{"label": label, "index": index,
                  "seats": [{"number": n, "col": c, "category": k} for n, c, k in seats]}
                 for label, (index, seats) in rows.items()],
    }


# Row B: a side seat, an aisle, two centre seats, an aisle, a side seat. Then a walkway, and
# row A with two centre seats.
HALL = layout({
    "B": (0, [(1, 1, SIDE), (2, 3, CENTRE), (3, 4, CENTRE), (4, 6, SIDE)]),
    "A": (2, [(1, 3, CENTRE), (2, 4, CENTRE)]),
})


def labels(screen) -> set[str]:
    return {f"{row['label']}{seat['number']}" for block in screen["layout"] for row in block["rows"]
            for seat in row["seats"]}


def test_a_screen_can_be_drawn_seat_by_seat(client, venue):
    r = client.post("/api/theatre/screens", headers=auth(venue["theatre_token"]),
                    json={"screen_name": "Hall", "layout": HALL})
    assert r.status_code == 201, r.text
    screen = r.json()
    assert (screen["seats"], screen["charge"]) == (6, 100)
    assert screen["sections"] == [{"name": "Side", "price": 100, "rows": 1, "seats": 2},
                                  {"name": "Centre", "price": 250, "rows": 2, "seats": 4}]

    [block] = screen["layout"]  # one block: columns are positions across the whole hall
    assert block["categories"] == [{"key": 0, "name": "Side", "price": 100},
                                   {"key": 1, "name": "Centre", "price": 250}]
    assert [(row["label"], row["index"]) for row in block["rows"]] == [("B", 0), ("A", 2)]
    assert [(s["number"], s["col"], s["category"]) for s in block["rows"][0]["seats"]] == [
        (1, 1, 0), (2, 3, 1), (3, 4, 1), (4, 6, 0)]


def test_seats_in_one_row_can_have_different_prices(client, venue, admin_token):
    r = client.put(f"/api/admin/screens/{venue['screen_id']}", headers=auth(admin_token),
                   json={"screen_name": "Screen 1", "layout": HALL})
    assert r.status_code == 200, r.text
    day = first_day(client, venue["show_id"])
    booking = book(client, register(client), venue["show_id"], day, "B1", "B2")
    assert booking.status_code == 201, booking.text
    assert booking.json()["amount"] == 100 + 250
    assert booking.json()["seat_labels"] == ["B1", "B2"]
    assert client.get(f"/api/shows/{venue['show_id']}").json()["prices"] == [100, 250]


def test_editing_a_layout_keeps_bookings_and_protects_booked_seats(client, venue):
    """The venue's Screen 1 starts as row B = B1 B2 (Rs 300) and row A = A1 | A2 A3 (Rs 100)."""
    theatre = auth(venue["theatre_token"])
    url = f"/api/theatre/screens/{venue['screen_id']}"
    show, day = venue["show_id"], first_day(client, venue["show_id"])
    customer = register(client)
    [b1_id] = seat_ids(client, show, day, "B1")

    upcoming = book(client, customer, show, day, "A2").json()
    cancelled = book(client, customer, show, day, "B1").json()
    assert client.post(f"/api/bookings/{cancelled['book_id']}/cancel", headers=auth(customer)).status_code == 200

    # A seat with an upcoming booking can't be dropped; nothing changes.
    without_a2 = layout({"A": (0, [(1, 1, SIDE), (3, 2, SIDE)])})
    r = client.put(url, headers=theatre, json={"screen_name": "Screen 1", "layout": without_a2})
    assert r.status_code == 409 and "A2" in r.json()["detail"], r.text
    assert labels(client.get("/api/theatre/me", headers=theatre).json()["screens"][0]) == {
        "B1", "B2", "A1", "A2", "A3"}

    # Row B goes (B1 only has a cancelled booking, B2 was never booked), A2 moves to the centre
    # price, and a new row C is added behind.
    changed = layout({"C": (0, [(1, 2, CENTRE)]),
                      "A": (1, [(1, 1, SIDE), (2, 2, CENTRE), (3, 3, SIDE)])})
    r = client.put(url, headers=theatre, json={"screen_name": "Big Screen", "layout": changed})
    assert r.status_code == 200, r.text
    assert r.json()["screen_name"] == "Big Screen" and r.json()["seats"] == 4
    assert labels(r.json()) == {"C1", "A1", "A2", "A3"}

    # The upcoming booking still holds A2, at the price it was sold for.
    assert sold_labels(client, show, day) == {"A2"}
    mine = {b["book_id"]: b for b in client.get("/api/bookings", headers=auth(customer)).json()}
    assert (mine[upcoming["book_id"]]["seat_labels"], mine[upcoming["book_id"]]["amount"]) == (["A2"], 100)
    assert mine[cancelled["book_id"]]["seat_labels"] == ["B1"]  # history survives the removed seat

    # New bookings use the new prices; the removed seat can no longer be booked.
    assert book(client, customer, show, day, "A3", "C1").json()["amount"] == 100 + 250
    r = client.post("/api/bookings", headers=auth(customer), json={
        "show_id": show, "ticket_date": day, "seat_ids": [b1_id], "otp": "123456"})
    assert r.status_code == 400

    # Bringing the label back brings the same seat back.
    with_b1 = layout({"C": (0, [(1, 2, CENTRE)]), "B": (1, [(1, 1, SIDE)]),
                      "A": (2, [(1, 1, SIDE), (2, 2, CENTRE), (3, 3, SIDE)])})
    assert client.put(url, headers=theatre, json={"screen_name": "Big Screen", "layout": with_b1}).status_code == 200
    assert seat_ids(client, show, day, "B1") == [b1_id]


def test_only_the_owning_theatre_or_the_admin_can_edit_a_screen(client, venue, admin_token):
    client.post("/api/admin/theatres", headers=auth(admin_token), json={
        "name": "Other", "address": "x", "place": "y", "state": "Kerala", "pin": "600001",
        "username": "other", "password": "otherpass"})
    other = client.post("/api/auth/login", json={
        "username": "other", "password": "otherpass", "portal": "theatre"}).json()["token"]
    body = {"screen_name": "Mine now", "layout": HALL}
    assert client.put(f"/api/theatre/screens/{venue['screen_id']}", headers=auth(other), json=body).status_code == 404
    assert client.put(f"/api/admin/screens/{venue['screen_id']}", headers=auth(register(client)),
                      json=body).status_code == 403
    assert client.put("/api/admin/screens/999999", headers=auth(admin_token), json=body).status_code == 404
    assert client.put(f"/api/admin/screens/{venue['screen_id']}", headers=auth(admin_token),
                      json=body).status_code == 200


@pytest.mark.parametrize("rows, problem", [
    ({"A": (0, [(1, 1, 0)]), "a": (1, [(1, 1, 0)])}, "row labels"),             # labels differ only by case
    ({"B": (1, [(1, 1, 0)]), "A": (0, [(1, 1, 0)])}, "back of the hall"),      # not back to front
    ({"A": (0, [(1, 1, 0), (1, 2, 0)])}, "same number"),
    ({"A": (0, [(1, 1, 0), (2, 1, 0)])}, "same position"),
    ({"A": (0, [(1, 1, 2)])}, "price category"),                                # only categories 0 and 1 exist
])
def test_inconsistent_layouts_are_rejected(rows, problem):
    with pytest.raises(ValidationError, match=problem):
        LayoutIn(**layout(rows))


def test_a_screen_needs_exactly_one_kind_of_layout():
    sections = [{"name": "Standard", "price": 100, "rows": 1, "seats_per_row": 2}]
    with pytest.raises(ValidationError):
        ScreenIn(screen_name="Both", sections=sections, layout=HALL)
    with pytest.raises(ValidationError):
        ScreenIn(screen_name="Neither")
    with pytest.raises(ValidationError):  # two categories with the same name
        LayoutIn(**layout({"A": (0, [(1, 1, 0)])}, categories=(("Gold", 100), ("gold", 200))))
