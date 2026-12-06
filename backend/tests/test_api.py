from conftest import PNG, auth, book, first_day, register, seat_ids, sold_labels


def test_browse_and_book_end_to_end(client, venue):
    movie = client.get(f"/api/movies/{venue['movie_id']}").json()
    assert movie["theatres"][0]["shows"][0]["show_id"] == venue["show_id"]
    assert client.get("/api/movies", params={"q": "god"}).json()[0]["movie_name"] == "Godha"

    show = client.get(f"/api/shows/{venue['show_id']}").json()
    assert show["prices"] == [100, 300]
    assert [s["show_id"] for s in show["other_shows"]] == [venue["show_id"]]
    day = show["dates"][0]["date"]
    assert show["dates"][0]["seats_left"] == 5

    sections = client.get(f"/api/shows/{venue['show_id']}/seats", params={"on": day}).json()["sections"]
    assert [(s["name"], s["price"], [r["label"] for r in s["rows"]]) for s in sections] == [
        ("Recliner", 300, ["B"]), ("Standard", 100, ["A"])]
    assert [seat["col"] for seat in sections[1]["rows"][0]["seats"]] == [1, 3, 4]  # aisle after A1

    token = register(client)
    r = client.post("/api/bookings", headers=auth(token), json={
        "show_id": venue["show_id"], "ticket_date": day, "otp": "123456",
        "seat_ids": seat_ids(client, venue["show_id"], day, "B1", "A2", "A3"),
        "amount": 1})  # a client-supplied amount must be ignored
    assert r.status_code == 201, r.text
    booking = r.json()
    assert booking["amount"] == 500
    assert booking["seat_labels"] == ["B1", "A2", "A3"]
    assert booking["movie_name"] == "Godha" and booking["start_time"] == "23:59"
    assert booking["ticket_id"].startswith("BKID")

    assert sold_labels(client, venue["show_id"], day) == {"B1", "A2", "A3"}
    assert client.get(f"/api/shows/{venue['show_id']}").json()["dates"][0]["seats_left"] == 2
    assert [b["book_id"] for b in client.get("/api/bookings", headers=auth(token)).json()] == [booking["book_id"]]

    # Theatre sees the ticket for that show time and date.
    tickets = client.get("/api/theatre/tickets", headers=auth(venue["theatre_token"]),
                         params={"show_time_id": venue["show_time_id"], "on": day}).json()
    assert tickets["tickets"][0]["viewer_name"] == "Asha"
    assert tickets["tickets"][0]["seat_labels"] == ["B1", "A2", "A3"]


def test_a_seat_cannot_be_sold_twice(client, venue):
    first, second = register(client, "one@example.com"), register(client, "two@example.com")
    day = first_day(client, venue["show_id"])
    assert book(client, first, venue["show_id"], day, "A2", "A3").status_code == 201
    r = book(client, second, venue["show_id"], day, "A1", "A3")
    assert r.status_code == 409 and "Seat A3 was just booked" in r.json()["detail"]
    assert sold_labels(client, venue["show_id"], day) == {"A2", "A3"}  # A1 was not taken either
    # The same seat on another date is a different ticket.
    other_day = client.get(f"/api/shows/{venue['show_id']}").json()["dates"][1]["date"]
    assert book(client, second, venue["show_id"], other_day, "A3").status_code == 201


def test_saved_screens_come_with_their_seat_layout(client, venue, admin_token):
    """The admin and theatre screen lists carry every seat, for the layout preview."""
    def rows(screen):
        return [(sec["name"], sec["price"], row["label"], [(s["number"], s["col"]) for s in row["seats"]])
                for sec in screen["layout"] for row in sec["rows"]]

    made = client.post(f"/api/admin/theatres/{venue['theatre_id']}/screens", headers=auth(admin_token), json={
        "screen_name": "Preview", "sections": [
            {"name": "Gold", "price": 300, "rows": 1, "seats_per_row": 2},
            {"name": "Silver", "price": 100, "rows": 1, "seats_per_row": 3, "aisles": [1]}]}).json()
    expected = [("Gold", 300, "B", [(1, 1), (2, 2)]), ("Silver", 100, "A", [(1, 1), (2, 3), (3, 4)])]
    assert rows(made) == expected

    for url, token in ((f"/api/admin/theatres/{venue['theatre_id']}", admin_token),
                       ("/api/theatre/me", venue["theatre_token"])):
        screens = client.get(url, headers=auth(token)).json()["screens"]
        assert rows(next(s for s in screens if s["screen_name"] == "Preview")) == expected


def test_seats_must_belong_to_the_show_screen(client, venue, admin_token):
    token = register(client)
    other = client.post(f"/api/admin/theatres/{venue['theatre_id']}/screens", headers=auth(admin_token), json={
        "screen_name": "Screen 2", "sections": [{"name": "Gold", "price": 50, "rows": 1, "seats_per_row": 2}]})
    foreign_seat = other.json()  # no seat ids in the summary: fetch one via the layout table
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    from app.database import engine
    from app.models import Seat
    with Session(engine) as s:
        seat_id = s.scalar(select(Seat.seat_id).where(Seat.screen_id == foreign_seat["screen_id"]))
    day = first_day(client, venue["show_id"])
    r = client.post("/api/bookings", headers=auth(token), json={
        "show_id": venue["show_id"], "ticket_date": day, "seat_ids": [seat_id], "otp": "123456"})
    assert r.status_code == 400
    r = client.post("/api/bookings", headers=auth(token), json={
        "show_id": venue["show_id"], "ticket_date": day, "seat_ids": list(range(1, 12)), "otp": "123456"})
    assert r.status_code == 422  # more than 10 seats


def test_wrong_otp_and_closed_dates_are_rejected(client, venue):
    token = register(client)
    day = first_day(client, venue["show_id"])
    assert book(client, token, venue["show_id"], day, "A1", otp="000000").status_code == 402
    assert sold_labels(client, venue["show_id"], day) == set()
    ids = seat_ids(client, venue["show_id"], day, "A1")
    assert client.post("/api/bookings", headers=auth(token), json={
        "show_id": venue["show_id"], "ticket_date": "2017-01-01", "seat_ids": ids, "otp": "123456"}).status_code == 400
    assert client.get(f"/api/shows/{venue['show_id']}/seats", params={"on": "2017-01-01"}).status_code == 400


def test_bookings_are_private_and_cancel_frees_seats(client, venue):
    owner, other = register(client, "owner@example.com"), register(client, "other@example.com")
    day = first_day(client, venue["show_id"])
    book_id = book(client, owner, venue["show_id"], day, "B1", "B2").json()["book_id"]

    assert client.get(f"/api/bookings/{book_id}", headers=auth(other)).status_code == 404
    assert client.post(f"/api/bookings/{book_id}/cancel", headers=auth(other)).status_code == 404
    assert client.post(f"/api/bookings/{book_id}/cancel").status_code == 401

    r = client.post(f"/api/bookings/{book_id}/cancel", headers=auth(owner))
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert r.json()["seat_labels"] == ["B1", "B2"]  # history keeps the seats
    assert sold_labels(client, venue["show_id"], day) == set()
    assert client.get(f"/api/shows/{venue['show_id']}").json()["dates"][0]["seats_left"] == 5
    # Released seats can be booked again, and cancelled rows never block a seat, even when
    # the same seat is cancelled more than once.
    again = book(client, other, venue["show_id"], day, "B1")
    assert again.status_code == 201
    assert client.post(f"/api/bookings/{again.json()['book_id']}/cancel", headers=auth(other)).status_code == 200
    assert book(client, owner, venue["show_id"], day, "B1").status_code == 201


def test_portals_are_isolated(client, venue, admin_token):
    customer = register(client)
    assert client.get("/api/theatre/me").status_code == 401
    assert client.get("/api/theatre/me", headers=auth(customer)).status_code == 403
    assert client.get("/api/admin/theatres", headers=auth(customer)).status_code == 403
    assert client.get("/api/admin/theatres", headers=auth(venue["theatre_token"])).status_code == 403
    assert client.get("/api/bookings", headers=auth(admin_token)).status_code == 403
    # A theatre login cannot be used on the customer login form, and vice versa.
    assert client.post("/api/auth/login", json={
        "username": "nadam", "password": "theatrepass", "portal": "customer"}).status_code == 401
    assert client.post("/api/auth/login", json={
        "username": "asha@example.com", "password": "secret123", "portal": "theatre"}).status_code == 401


def test_theatre_cannot_touch_another_theatres_screens(client, venue, admin_token):
    other = client.post("/api/admin/theatres", headers=auth(admin_token), json={
        "name": "Smitha", "address": "x", "place": "Adoor", "state": "Kerala", "pin": "691523",
        "username": "smitha", "password": "smithapass"}).json()
    other_token = client.post("/api/auth/login", json={
        "username": "smitha", "password": "smithapass", "portal": "theatre"}).json()["token"]
    assert client.post(f"/api/theatre/screens/{venue['screen_id']}/show-times", headers=auth(other_token),
                       json={"name": "Noon", "start_time": "10:00"}).status_code == 404
    assert client.patch(f"/api/theatre/shows/{venue['show_id']}", headers=auth(other_token),
                        json={"running": True}).status_code == 404
    assert client.get("/api/theatre/shows", headers=auth(other_token)).json() == []
    assert other["id"] != venue["theatre_id"]


def test_uploads_must_be_images(client, venue):
    form = {"movie_name": "X", "cast": "Y", "description": "Z", "release_date": "2026-01-01"}
    for name, data in [("shell.php", b"<?php system($_GET['c']); ?>"), ("fake.png", b"<?php ?>")]:
        r = client.post("/api/theatre/movies", headers=auth(venue["theatre_token"]), data=form,
                        files={"image": (name, data, "image/png")})
        assert r.status_code == 400, name
    r = client.post("/api/theatre/movies", headers=auth(venue["theatre_token"]),
                    data={**form, "video_url": "javascript:alert(1)"}, files={"image": ("a.png", PNG, "image/png")})
    assert r.status_code == 422


def test_admin_remove_movie_keeps_bookings(client, venue, admin_token):
    token = register(client)
    day = client.get(f"/api/shows/{venue['show_id']}").json()["dates"][0]["date"]
    book(client, token, venue["show_id"], day, "A1")
    assert client.delete(f"/api/admin/movies/{venue['movie_id']}", headers=auth(admin_token)).status_code == 200
    assert client.get(f"/api/movies/{venue['movie_id']}").status_code == 404
    assert client.get(f"/api/shows/{venue['show_id']}").status_code == 404
    assert len(client.get("/api/bookings", headers=auth(token)).json()) == 1


def test_register_rejects_duplicate_email_and_contact_saves(client, admin_token):
    register(client)
    r = client.post("/api/auth/register", json={
        "name": "Asha", "email": "ASHA@example.com", "phone": "9876543210", "age": 25, "gender": "Female",
        "password": "secret123"})
    assert r.status_code == 409
    assert client.post("/api/contact", json={"name": "A", "email": "a@b.co", "mobile": "9876543210",
                                             "subject": "Hello"}).status_code == 201
    assert client.get("/api/admin/messages", headers=auth(admin_token)).json()[0]["subject"] == "Hello"


def test_admin_can_set_and_clear_a_trailer_link(client, venue, admin_token):
    url = f"/api/admin/movies/{venue['movie_id']}/trailer"
    link = "https://www.youtube.com/watch?v=abc123"
    r = client.put(url, headers=auth(admin_token), data={"video_url": f"  {link} "})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/movies/{venue['movie_id']}").json()["video_url"] == link
    for bad in ("javascript:alert(1)", "www.youtube.com/watch?v=x"):  # only http(s) links
        assert client.put(url, headers=auth(admin_token), data={"video_url": bad}).status_code == 422
    assert client.put(url, headers=auth(admin_token), data={"video_url": ""}).json()["video_url"] == ""
    assert client.put(url, headers=auth(venue["theatre_token"]), data={"video_url": link}).status_code == 403
    assert client.put("/api/admin/movies/999999/trailer", headers=auth(admin_token),
                      data={"video_url": link}).status_code == 404


def test_admin_can_replace_a_poster(client, venue, admin_token):
    url = f"/api/admin/movies/{venue['movie_id']}/poster"
    old = client.get(f"/api/movies/{venue['movie_id']}").json()["image"]
    r = client.put(url, headers=auth(admin_token), files={"image": ("official.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    new = r.json()["image"]
    assert new != old and new.startswith("images/") and new.endswith(".png")
    assert client.get(f"/media/{new}").status_code == 200
    assert client.put(url, headers=auth(admin_token),
                      files={"image": ("x.php", b"<?php ?>", "image/png")}).status_code == 400
    assert client.put(url, headers=auth(venue["theatre_token"]),
                      files={"image": ("a.png", PNG, "image/png")}).status_code == 403
