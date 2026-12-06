"""Logging in with a one-time code sent by email."""
import base64
import logging
import re
import smtplib
import socket
import threading

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config, login_codes, mailer
from app.database import engine
from app.models import Login, LoginCode, OAuthIdentity, Registration, VerifiedEmail
from app.security import NO_PASSWORD, hash_password
from conftest import auth, register
from test_oauth import idp, sign_in as google_sign_in  # noqa: F401  (idp is a fixture)

EMAIL = "asha@example.com"
GOOGLE_EMAIL = "asha.google@example.com"  # the address of the fake provider's default user


@pytest.fixture()
def outbox(monkeypatch):
    """The emails the site sends, caught before they leave."""
    sent = []
    monkeypatch.setattr(mailer, "_send_smtp", sent.append)
    return sent


class Clock:
    now = 1_800_000_000

    def tick(self, seconds: int) -> None:
        self.now += seconds


@pytest.fixture()
def clock(monkeypatch):
    """A clock the test can move forward."""
    c = Clock()
    monkeypatch.setattr(login_codes, "_now", lambda: c.now)
    return c


def text_of(message) -> str:
    """The plain-text version of an email."""
    return message.get_body(("plain",)).get_content()


def html_of(message) -> str:
    return message.get_body(("html",)).get_content()


def code_in(message) -> str:
    [code] = re.findall(r"\b\d{6}\b", text_of(message))
    return code


def another(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def ask(client, email=EMAIL):
    return client.post("/api/auth/email-code/start", json={"email": email})


def enter(client, code, email=EMAIL):
    return client.post("/api/auth/email-code/verify", json={"email": email, "code": code})


def log_in(client, outbox, clock, email=EMAIL):
    """Ask for a code and enter it."""
    clock.tick(61)  # past the wait between two codes
    assert ask(client, email).status_code == 200
    return enter(client, code_in(outbox[-1]), email)


def rows(model) -> list:
    with Session(engine) as s:
        return s.scalars(select(model)).all()


def user_id_of(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["user_id"]


# ---- The happy path ----------------------------------------------------------

def test_a_code_logs_a_new_person_in_and_makes_their_account(client, outbox, clock):
    r = ask(client)
    assert r.status_code == 200 and EMAIL in r.json()["message"]

    [message] = outbox
    code = code_in(message)
    assert message["To"] == EMAIL
    assert message["From"] == "Movie Booking <tickets@example.com>"
    assert message["Subject"] == f"{code} is your Movie Booking login code"
    assert "expires in 10 minutes" in text_of(message)

    r = enter(client, code)
    assert r.status_code == 200, r.text
    session = r.json()
    assert set(session) == {"token", "role", "user_id", "name"}
    assert (session["role"], session["name"]) == ("customer", "asha")
    assert client.get("/api/bookings", headers=auth(session["token"])).json() == []

    [user], [login], [proof] = rows(Registration), rows(Login), rows(VerifiedEmail)
    assert (user.email, user.phone) == (EMAIL, "")
    assert (login.username, login.password) == (EMAIL, NO_PASSWORD)
    assert (proof.user_id, proof.email) == (user.user_id, EMAIL)
    assert rows(LoginCode) == []  # the code is used up

    again = log_in(client, outbox, clock)
    assert again.status_code == 200 and again.json()["user_id"] == session["user_id"]
    assert "notice" not in again.json() and len(rows(Registration)) == 1


def test_the_address_is_tidied_before_it_is_used(client, outbox, clock):
    assert ask(client, "  Asha@Example.COM ").status_code == 200
    assert outbox[-1]["To"] == EMAIL
    assert enter(client, f" {code_in(outbox[-1])} ", "ASHA@example.com").status_code == 200


def test_the_login_page_is_told_whether_codes_are_on(client, monkeypatch):
    assert client.get("/api/auth/email-code").json() == {
        "enabled": True, "digits": 6, "minutes": 10, "resend_seconds": 60}
    monkeypatch.setattr(config, "SMTP_PASSWORD", "")
    assert client.get("/api/auth/email-code").json()["enabled"] is False
    assert ask(client).status_code == 404
    assert enter(client, "123456").status_code == 404
    monkeypatch.setattr(config, "EMAIL_CODES_IN_LOG", True)
    assert client.get("/api/auth/email-code").json()["enabled"] is True


# ---- What makes a code safe --------------------------------------------------

def test_the_code_is_not_kept_readable(client, outbox, clock):
    ask(client)
    code = code_in(outbox[-1])
    [row] = rows(LoginCode)
    assert code not in row.code_hash and len(row.code_hash) == 64
    assert row.code_hash == login_codes._hash(EMAIL, code)
    assert row.code_hash != login_codes._hash("someone.else@example.com", code)  # tied to the address


def test_five_wrong_tries_kill_a_code(client, outbox, clock):
    ask(client)
    code = code_in(outbox[-1])
    for _ in range(4):
        r = enter(client, another(code))
        assert r.status_code == 400 and "not right" in r.json()["detail"]
    r = enter(client, another(code))
    assert r.status_code == 400 and "Too many wrong tries" in r.json()["detail"]
    r = enter(client, code)  # even the right code is too late now
    assert r.status_code == 400 and "Too many wrong tries" in r.json()["detail"]
    assert rows(Registration) == []
    assert log_in(client, outbox, clock).status_code == 200  # a new code works


def test_the_right_code_on_the_fifth_try_still_works(client, outbox, clock):
    ask(client)
    code = code_in(outbox[-1])
    for _ in range(4):
        assert enter(client, another(code)).status_code == 400
    assert enter(client, code).status_code == 200


def test_a_code_expires_after_ten_minutes(client, outbox, clock):
    ask(client)
    clock.tick(10 * 60 - 1)
    assert enter(client, another(code_in(outbox[-1]))).status_code == 400  # still alive: a try is counted
    clock.tick(1)
    r = enter(client, code_in(outbox[-1]))
    assert r.status_code == 400 and "expired" in r.json()["detail"]
    assert rows(Registration) == []


def test_a_code_works_once(client, outbox, clock):
    ask(client)
    code = code_in(outbox[-1])
    assert enter(client, code).status_code == 200
    assert enter(client, code).status_code == 400


def test_only_the_newest_code_counts(client, outbox, clock):
    ask(client)
    first = code_in(outbox[-1])
    clock.tick(61)
    ask(client)
    second = code_in(outbox[-1])
    if first != second:
        assert enter(client, first).status_code == 400
    assert enter(client, second).status_code == 200


def test_a_code_belongs_to_the_address_it_was_sent_to(client, outbox, clock):
    ask(client)
    code = code_in(outbox[-1])
    assert enter(client, code, "mallory@example.com").status_code == 400
    assert rows(Registration) == []
    assert enter(client, code).status_code == 200  # and trying it elsewhere cost the owner nothing


@pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", "12 456", ""])
def test_only_six_digits_are_ever_checked(client, outbox, clock, code):
    ask(client)
    assert enter(client, code).status_code == 422
    assert rows(LoginCode)[0].tries == 0


# ---- Limits on asking --------------------------------------------------------

def test_one_code_a_minute_and_ten_unused_codes_a_day_per_address(client, outbox, clock):
    assert ask(client).status_code == 200
    r = ask(client)
    assert r.status_code == 429 and "wait a minute" in r.json()["detail"]
    assert ask(client, "someone.else@example.com").status_code == 200  # the wait is per address
    for _ in range(9):
        clock.tick(61)
        assert ask(client).status_code == 200
    clock.tick(61)
    r = ask(client)
    assert r.status_code == 429 and "today" in r.json()["detail"]
    assert len([m for m in outbox if m["To"] == EMAIL]) == 10
    clock.tick(24 * 3600)
    assert ask(client).status_code == 200


def test_codes_that_were_used_do_not_count_against_the_day(client, outbox, clock):
    for _ in range(12):
        assert log_in(client, outbox, clock).status_code == 200


def test_the_whole_site_sends_only_so_many_codes_an_hour(client, outbox, clock, monkeypatch):
    monkeypatch.setattr(login_codes, "MAX_CODES_PER_HOUR", 3)
    for n in range(3):
        assert ask(client, f"person{n}@example.com").status_code == 200
    r = ask(client, "person3@example.com")
    assert r.status_code == 429 and "right now" in r.json()["detail"]
    clock.tick(3601)
    assert ask(client, "person3@example.com").status_code == 200


def test_the_answer_does_not_say_whether_the_address_has_an_account(client, outbox, clock):
    register(client, email=EMAIL)
    known, unknown = ask(client, EMAIL), ask(client, "nobody@example.com")
    assert known.status_code == unknown.status_code == 200
    assert known.json()["message"].replace(EMAIL, "@") == unknown.json()["message"].replace("nobody@example.com", "@")
    assert len(outbox) == 2  # both are emailed


def test_an_email_that_could_not_be_sent_leaves_nothing_behind(client, monkeypatch, clock):
    def broken(message):
        raise smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")

    monkeypatch.setattr(mailer, "_send_smtp", broken)
    r = ask(client)
    assert r.status_code == 502 and "could not be sent" in r.json()["detail"]
    assert "535" not in r.text and rows(LoginCode) == []

    sent = []
    monkeypatch.setattr(mailer, "_send_smtp", sent.append)
    assert ask(client).status_code == 200  # no minute to wait after a failure


# ---- Accounts ----------------------------------------------------------------

def test_a_code_gives_the_addresss_owner_a_password_account_and_switches_the_password_off(client, outbox, clock):
    """Anyone can register any address with a password. Whoever can read the mailbox owns the
    account, and a password set before that was proven cannot be trusted."""
    registered = user_id_of(client, register(client, email=EMAIL))

    r = log_in(client, outbox, clock)
    assert r.status_code == 200 and r.json()["user_id"] == registered
    assert "password has been switched off" in r.json()["notice"]
    assert client.post("/api/auth/login", json={"username": EMAIL, "password": "secret123",
                                                "portal": "customer"}).status_code == 401
    [proof] = rows(VerifiedEmail)
    assert proof.user_id == registered

    again = log_in(client, outbox, clock)  # said once, not every time
    assert again.status_code == 200 and "notice" not in again.json()
    assert len(rows(Registration)) == 1


def test_a_password_given_after_the_address_was_proven_is_kept(client, outbox, clock):
    assert log_in(client, outbox, clock).status_code == 200
    with Session(engine) as s:  # what scripts/set_password.py does
        s.scalar(select(Login).where(Login.username == EMAIL)).password = hash_password("chosen-later")
        s.commit()
    r = log_in(client, outbox, clock)
    assert r.status_code == 200 and "notice" not in r.json()
    assert client.post("/api/auth/login", json={"username": EMAIL, "password": "chosen-later",
                                                "portal": "customer"}).status_code == 200


def test_a_theatre_or_admin_address_does_not_become_a_customer(client, admin_token, outbox, clock):
    client.post("/api/admin/theatres", headers=auth(admin_token), json={
        "name": "Nadam", "address": "Main Road", "place": "Adoor", "state": "Kerala", "pin": "691523",
        "username": "owner@example.com", "password": "theatrepass"})
    r = log_in(client, outbox, clock, "owner@example.com")
    assert r.status_code == 409 and "theatre or admin" in r.json()["detail"]
    assert rows(Registration) == []
    assert client.post("/api/auth/login", json={"username": "owner@example.com", "password": "theatrepass",
                                                "portal": "theatre"}).status_code == 200


# ---- Together with Google sign-in --------------------------------------------

def test_a_code_logs_into_an_account_that_was_made_with_google(client, idp, outbox, clock):  # noqa: F811
    made = google_sign_in(client, idp).json()
    r = log_in(client, outbox, clock, GOOGLE_EMAIL)
    assert r.status_code == 200 and r.json()["user_id"] == made["user_id"] and "notice" not in r.json()
    assert len(rows(Registration)) == 1


def test_google_joins_an_account_whose_address_was_proven_by_a_code(client, idp, outbox, clock):  # noqa: F811
    made = log_in(client, outbox, clock, GOOGLE_EMAIL).json()
    r = google_sign_in(client, idp)
    assert r.status_code == 200 and r.json()["user_id"] == made["user_id"]
    [identity] = rows(OAuthIdentity)
    assert identity.user_id == made["user_id"] and len(rows(Registration)) == 1


def test_google_refuses_a_password_account_until_a_code_proves_the_address(client, idp, outbox, clock):  # noqa: F811
    registered = user_id_of(client, register(client, email=GOOGLE_EMAIL))
    r = google_sign_in(client, idp)
    assert r.status_code == 409 and "your password or a login code" in r.json()["detail"]
    assert rows(OAuthIdentity) == []

    assert log_in(client, outbox, clock, GOOGLE_EMAIL).json()["user_id"] == registered
    r = google_sign_in(client, idp)
    assert r.status_code == 200 and r.json()["user_id"] == registered


def test_a_second_google_account_with_the_same_address_is_refused(client, idp):  # noqa: F811
    assert google_sign_in(client, idp).status_code == 200
    other = {"sub": "another-google-account", "email": GOOGLE_EMAIL, "email_verified": True, "name": "Impostor"}
    r = google_sign_in(client, idp, other)
    assert r.status_code == 409 and "different Google account" in r.json()["detail"]
    assert len(rows(OAuthIdentity)) == 1


# ---- What the email looks like -------------------------------------------------

def test_the_code_email_comes_as_plain_text_and_as_html(client, outbox, clock):
    ask(client)
    [message] = outbox
    code = code_in(message)
    assert message.get_content_type() == "multipart/alternative"
    # Plain text first, HTML last: an email program shows the last version it can.
    assert [part.get_content_type() for part in message.iter_parts()] == ["text/plain", "text/html"]

    page = html_of(message)
    for said_in_both in (code, "Movie Booking", "once", "ignore this email", "Nobody from Movie Booking will ask you for it"):
        assert said_in_both in text_of(message) and said_in_both in page, said_in_both
    assert "expires in 10 minutes" in text_of(message)
    assert "expires in <strong>10&nbsp;minutes</strong>" in page
    assert f">{code}</td>" in page  # the code is real text in one piece, so it can be copied


def test_the_html_email_loads_nothing_and_runs_nothing(client, outbox, clock):
    """No images, links, scripts or forms: nothing for an email program to block, nothing that
    tells anyone the email was opened, and nowhere a link could lead."""
    ask(client)
    page = html_of(outbox[-1]).lower()
    for forbidden in ("http://", "https://", "<img", "<a ", "<script", "<form", "<iframe", "<link", "url(", "@import", " src="):
        assert forbidden not in page, forbidden
    assert page.count("<style") == 1  # only the dark colour scheme
    assert 'role="presentation"' in page and '<html lang="en">' in page


def test_the_site_name_cannot_break_the_email(client, outbox, clock, monkeypatch):
    monkeypatch.setattr(config, "SITE_NAME", 'Movies <b>& "Co"')
    ask(client)
    [message] = outbox
    assert message["Subject"].endswith('is your Movies <b>& "Co" login code')
    page = html_of(message)
    assert "Movies &lt;b&gt;&amp; &quot;Co&quot;" in page
    assert "<b>" not in page and 'Movies <b>& "Co"' in text_of(message)


# ---- Sending the email -------------------------------------------------------

class FakeMailServer(threading.Thread):
    """Just enough of an SMTP server to take one email."""

    def __init__(self):
        super().__init__(daemon=True)
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]
        self.commands: list[str] = []
        self.email = b""

    def run(self):
        connection, _ = self.listener.accept()
        with connection, connection.makefile("rwb") as wire:
            def say(text: str) -> None:
                wire.write(text.encode() + b"\r\n")
                wire.flush()

            say("220 fake mail server")
            while line := wire.readline().decode().rstrip("\r\n"):
                self.commands.append(line)
                verb = line.split(" ")[0].upper()
                if verb == "EHLO":
                    say("250-fake\r\n250 AUTH PLAIN LOGIN")
                elif verb == "AUTH":
                    say("235 accepted")
                elif verb in ("MAIL", "RCPT"):
                    say("250 ok")
                elif verb == "DATA":
                    say("354 go on")
                    while (chunk := wire.readline()) != b".\r\n":
                        self.email += chunk
                    say("250 queued")
                elif verb == "QUIT":
                    say("221 bye")
                    break
                else:
                    say("502 not understood")
        self.listener.close()


def test_an_email_goes_out_over_smtp_after_logging_in(monkeypatch):
    server = FakeMailServer()
    server.start()
    monkeypatch.setattr(config, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(config, "SMTP_PORT", server.port)

    mailer.send("asha@example.com", "123456 is your Movie Booking login code", "Your login code is 123456\n",
                "<p>Your login code is <b>123456</b></p>")
    server.join(timeout=10)

    login = next(c for c in server.commands if c.startswith("AUTH PLAIN "))
    assert base64.b64decode(login.split(" ")[2]) == b"\0tickets@example.com\0test-app-password"
    said = [c.lower() for c in server.commands]
    assert "mail from:<tickets@example.com>" in said and "rcpt to:<asha@example.com>" in said
    assert server.commands.index(login) < said.index("mail from:<tickets@example.com>")  # logs in first
    assert b"Subject: 123456 is your Movie Booking login code" in server.email
    assert b"Your login code is 123456" in server.email  # the plain-text version
    assert b"multipart/alternative" in server.email and b"<b>123456</b>" in server.email  # and the HTML one


def test_the_mail_password_is_never_sent_unencrypted_to_another_machine(monkeypatch):
    def no_connection(*args, **kwargs):
        raise AssertionError("must not connect")

    monkeypatch.setattr(config, "SMTP_HOST", "mail.example.com")
    monkeypatch.setattr(smtplib, "SMTP", no_connection)
    with pytest.raises(mailer.MailError, match="starttls"):
        mailer.send("asha@example.com", "Hello", "Hello\n")


def test_a_mail_server_that_cannot_be_reached_is_a_mail_error():
    with pytest.raises(mailer.MailError):  # conftest points email at localhost:9, where nothing listens
        mailer.send("asha@example.com", "Hello", "Hello\n")


def test_nothing_extra_can_be_smuggled_into_an_email(client, outbox):
    with pytest.raises(mailer.MailError):
        mailer.send("asha@example.com\nBcc: everyone@example.com", "Hello", "Hello\n")
    assert ask(client, "asha@example.com\nBcc: everyone@example.com").status_code == 422
    assert outbox == []


def test_development_mode_writes_the_email_to_the_log_instead(client, monkeypatch, clock, caplog):
    monkeypatch.setattr(config, "SMTP_PASSWORD", "")
    monkeypatch.setattr(config, "EMAIL_CODES_IN_LOG", True)
    with caplog.at_level(logging.WARNING, logger="app.mailer"):
        assert ask(client).status_code == 200
    [code] = re.findall(r"\b(\d{6}) is your", caplog.text)
    assert "EMAIL NOT SENT" in caplog.text
    assert enter(client, code).status_code == 200
