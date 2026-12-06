"""Logging in with a phone number and an OTP sent by text.

Twilio's Verify service is played by FakeTwilio, wired in where the site would call it."""
import base64
import logging
import re
import secrets

import pytest

from app import config, login_codes, phone_login
from app.models import Login, LoginCode, Registration
from app.remote import NoAnswer
from app.security import NO_PASSWORD
from conftest import auth, register
from test_login_codes import clock, outbox, rows, user_id_of  # noqa: F401  (clock and outbox are fixtures)

PHONE = "9876543210"
E164 = "+919876543210"


class FakeTwilio:
    """Verify as documented: it makes the code, allows five tries, and forgets a verification
    once it is approved (so later checks get 404)."""

    ACCOUNT, TOKEN, SERVICE = "ACtest0000", "the-auth-token", "VAtest0000"

    def __init__(self):
        self.pending: dict[str, dict] = {}  # phone -> {"code", "tries"}
        self.requests: list[tuple[str, dict]] = []  # (action, form) of every call
        self.refuse_send: tuple[int, dict] | None = None  # what to answer a send with, if not yes
        self.unreachable = False

    def __call__(self, url, form=None, headers=None):
        if self.unreachable:
            raise NoAnswer("ConnectionRefusedError: nobody home")
        prefix = f"https://verify.twilio.com/v2/Services/{self.SERVICE}/"
        assert url.startswith(prefix), url
        action = url[len(prefix):]
        self.requests.append((action, dict(form)))
        login = "Basic " + base64.b64encode(f"{self.ACCOUNT}:{self.TOKEN}".encode()).decode()
        if (headers or {}).get("Authorization") != login:
            return 401, {"code": 20003, "message": "Authenticate", "status": 401}
        phone = form["To"]
        if action == "Verifications":
            assert form["Channel"] == "sms"
            if self.refuse_send:
                return self.refuse_send
            self.pending[phone] = {"code": f"{secrets.randbelow(10 ** 6):06d}", "tries": 0}
            return 201, {"sid": "VE1", "to": phone, "channel": "sms", "status": "pending", "valid": False}
        assert action == "VerificationCheck"
        verification = self.pending.get(phone)
        if verification is None:
            return 404, {"code": 20404, "message": "The requested resource was not found", "status": 404}
        verification["tries"] += 1
        if verification["tries"] > 5:
            return 429, {"code": 60202, "message": "Max check attempts reached", "status": 429}
        if form["Code"] != verification["code"]:
            return 200, {"to": phone, "status": "pending", "valid": False}
        del self.pending[phone]
        return 200, {"to": phone, "status": "approved", "valid": True}

    def sends(self) -> list[dict]:
        return [form for action, form in self.requests if action == "Verifications"]


@pytest.fixture()
def twilio(monkeypatch):
    fake = FakeTwilio()
    monkeypatch.setattr(config, "TWILIO_ACCOUNT_SID", fake.ACCOUNT)
    monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", fake.TOKEN)
    monkeypatch.setattr(config, "TWILIO_VERIFY_SERVICE_SID", fake.SERVICE)
    monkeypatch.setattr(phone_login, "_request", fake)
    return fake


def ask(client, phone=PHONE):
    return client.post("/api/auth/phone-code/start", json={"phone": phone})


def enter(client, code, phone=PHONE):
    return client.post("/api/auth/phone-code/verify", json={"phone": phone, "code": code})


def another(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def log_in(client, twilio, clock, phone=PHONE):  # noqa: F811
    """Ask for an OTP and enter it."""
    clock.tick(61)  # past the wait between two texts
    assert ask(client, phone).status_code == 200
    return enter(client, twilio.pending[phone_login.normalise(phone)]["code"], phone)


# ---- The happy path ----------------------------------------------------------

def test_an_otp_logs_a_new_number_in_and_makes_its_account(client, twilio, clock):  # noqa: F811
    r = ask(client)
    assert r.status_code == 200, r.text
    assert r.json() == {"message": "We sent a 6-digit OTP to +91 98765 43210.", "phone": "+91 98765 43210"}
    assert twilio.requests == [("Verifications", {"To": E164, "Channel": "sms"})]

    code = twilio.pending[E164]["code"]
    r = enter(client, code)
    assert r.status_code == 200, r.text
    session = r.json()
    assert set(session) == {"token", "role", "user_id", "name"}
    assert (session["role"], session["name"]) == ("customer", "Guest 3210")
    assert twilio.requests[-1] == ("VerificationCheck", {"To": E164, "Code": code})
    assert client.get("/api/bookings", headers=auth(session["token"])).json() == []

    [user], [login] = rows(Registration), rows(Login)
    assert (user.name, user.email, user.phone) == ("Guest 3210", "", PHONE)
    assert (login.username, login.password) == (E164, NO_PASSWORD)
    assert rows(LoginCode) == []  # a text that led to a login is no longer counted

    again = log_in(client, twilio, clock)
    assert again.status_code == 200 and again.json()["user_id"] == session["user_id"]
    assert len(rows(Registration)) == 1


def test_the_login_page_is_told_whether_phone_login_is_on(client, monkeypatch):
    info = client.get("/api/auth/phone-code").json()
    assert info == {"enabled": False, "digits": 6, "minutes": 10, "resend_seconds": 60, "country_code": "+91"}
    assert ask(client).status_code == 404 and enter(client, "123456").status_code == 404
    assert ask(client, "not a number").status_code == 404  # off is off, whatever is typed

    monkeypatch.setattr(config, "SMS_CODES_IN_LOG", True)
    assert client.get("/api/auth/phone-code").json()["enabled"] is True
    monkeypatch.setattr(config, "SMS_CODES_IN_LOG", False)

    monkeypatch.setattr(config, "TWILIO_ACCOUNT_SID", "ACtest")
    monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", "token")
    assert client.get("/api/auth/phone-code").json()["enabled"] is False  # all three values are needed
    monkeypatch.setattr(config, "TWILIO_VERIFY_SERVICE_SID", "VAtest")
    assert client.get("/api/auth/phone-code").json()["enabled"] is True


# ---- Phone numbers -----------------------------------------------------------

@pytest.mark.parametrize("typed", ["98765 43210", "09876543210", "+91 98765-43210", "919876543210",
                                   "(98765) 43210", "  +919876543210  ", "98765.43210"])
def test_a_number_can_be_typed_the_ways_people_write_it(client, twilio, clock, typed):  # noqa: F811
    assert ask(client, typed).status_code == 200
    assert twilio.sends() == [{"To": E164, "Channel": "sms"}]
    assert enter(client, twilio.pending[E164]["code"], typed).status_code == 200


@pytest.mark.parametrize("typed", [
    "12345",              # too short
    "98765432101",        # too long
    "5876543210",         # Indian mobile numbers start with 6 to 9
    "+91 12345 67890",
    "+1 415 555 2671",    # another country
    "+44 7911 123456",
    "0091 9876543210",
    "abcdefghij",
    "98765x3210",
])
def test_only_indian_mobile_numbers_are_texted(client, twilio, clock, typed):  # noqa: F811
    r = ask(client, typed)
    assert r.status_code == 422 and "10-digit Indian mobile number" in r.json()["detail"]
    assert enter(client, "123456", typed).status_code == 422
    assert twilio.requests == [] and rows(LoginCode) == []


# ---- Entering the OTP --------------------------------------------------------

def test_a_wrong_otp_does_not_log_in(client, twilio, clock):  # noqa: F811
    ask(client)
    code = twilio.pending[E164]["code"]
    r = enter(client, another(code))
    assert r.status_code == 400 and "not right" in r.json()["detail"]
    assert rows(Registration) == []
    assert enter(client, code).status_code == 200


def test_an_otp_twilio_no_longer_knows_has_expired(client, twilio, clock):  # noqa: F811
    ask(client)
    code = twilio.pending.pop(E164)["code"]  # Twilio forgets an OTP when its ten minutes are over
    r = enter(client, code)
    assert r.status_code == 400 and "expired or was already used" in r.json()["detail"]
    assert twilio.requests[-1][0] == "VerificationCheck" and rows(Registration) == []


def test_twilio_is_only_asked_about_numbers_this_site_texted(client, twilio, clock):  # noqa: F811
    """Otherwise anyone could use the site to try codes on Twilio, for any number."""
    twilio.pending[E164] = {"code": "123456", "tries": 0}  # an OTP that was not asked for here
    r = enter(client, "123456")
    assert r.status_code == 400 and "expired or was already used" in r.json()["detail"]
    assert twilio.requests == [] and rows(Registration) == []

    ask(client)
    code = twilio.pending[E164]["code"]
    clock.tick(10 * 60)  # the site's ten minutes are over
    assert enter(client, code).status_code == 400
    assert [action for action, _ in twilio.requests] == ["Verifications"]

    assert log_in(client, twilio, clock).status_code == 200
    asked = len(twilio.requests)
    r = enter(client, "123456")  # the OTP is used up, so nothing is waiting for this number
    assert r.status_code == 400 and "expired or was already used" in r.json()["detail"]
    assert len(twilio.requests) == asked


def test_too_many_wrong_tries_are_reported_as_such(client, twilio, clock):  # noqa: F811
    ask(client)
    code = twilio.pending[E164]["code"]
    for _ in range(5):
        assert enter(client, another(code)).status_code == 400
    r = enter(client, code)
    assert r.status_code == 400 and "Too many wrong tries" in r.json()["detail"]
    assert rows(Registration) == []


@pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", ""])
def test_only_six_digits_are_ever_sent_for_checking(client, twilio, clock, code):  # noqa: F811
    ask(client)
    assert enter(client, code).status_code == 422
    assert [action for action, _ in twilio.requests] == ["Verifications"]


# ---- The site's own limits come before any text is sent --------------------------

def test_one_text_a_minute_and_five_unused_a_day_per_number(client, twilio, clock):  # noqa: F811
    assert ask(client).status_code == 200
    r = ask(client)
    assert r.status_code == 429 and "wait a minute" in r.json()["detail"]
    assert ask(client, "9123456789").status_code == 200  # the wait is per number
    for _ in range(4):
        clock.tick(61)
        assert ask(client).status_code == 200
    clock.tick(61)
    r = ask(client)
    assert r.status_code == 429 and "today" in r.json()["detail"]
    assert len([s for s in twilio.sends() if s["To"] == E164]) == 5  # refused ones never reach Twilio
    clock.tick(24 * 3600)
    assert ask(client).status_code == 200


def test_texts_that_led_to_a_login_do_not_count_against_the_number(client, twilio, clock):  # noqa: F811
    for _ in range(7):
        assert log_in(client, twilio, clock).status_code == 200


def test_texts_and_emails_have_their_own_limits_for_the_whole_site(client, twilio, clock, outbox, monkeypatch):  # noqa: F811
    monkeypatch.setattr(login_codes, "MAX_TEXTS_PER_HOUR", 2)
    monkeypatch.setattr(login_codes, "MAX_CODES_PER_HOUR", 1)

    def email(address):
        return client.post("/api/auth/email-code/start", json={"email": address})

    assert email("asha@example.com").status_code == 200
    assert ask(client, "9000000001").status_code == 200  # the email did not use up a text
    assert ask(client, "9000000002").status_code == 200
    r = ask(client, "9000000003")
    assert r.status_code == 429 and "right now" in r.json()["detail"]
    assert email("other@example.com").status_code == 429  # one email an hour, however many texts
    clock.tick(3601)
    assert ask(client, "9000000003").status_code == 200 and email("other@example.com").status_code == 200


def test_the_answer_does_not_say_whether_the_number_has_an_account(client, twilio, clock):  # noqa: F811
    assert log_in(client, twilio, clock).status_code == 200
    clock.tick(61)
    known, unknown = ask(client), ask(client, "9123456789")
    assert known.status_code == unknown.status_code == 200
    assert known.json()["message"].replace("98765 43210", "#") == unknown.json()["message"].replace("91234 56789", "#")


# ---- When Twilio says no -----------------------------------------------------

def test_a_text_twilio_refuses_is_reported_and_leaves_nothing_to_wait_for(client, twilio, clock, caplog):  # noqa: F811
    twilio.refuse_send = (400, {"code": 21608, "status": 400,
                                "message": f"The number {E164} is unverified. Trial accounts cannot send to it."})
    with caplog.at_level(logging.WARNING, logger="app.phone_login"):
        r = ask(client)
    assert r.status_code == 502 and "(error 21608)" in r.json()["detail"]
    assert E164 not in r.text and rows(LoginCode) == []
    assert "+91******3210" in caplog.text and "error 21608" in caplog.text  # the log names it, with the number masked

    twilio.refuse_send = None
    assert ask(client).status_code == 200  # no minute to wait after a failure


@pytest.mark.parametrize("answer, status, says", [
    ((429, {"code": 60203, "message": "Max send attempts reached", "status": 429}), 429, "Too many OTPs"),
    ((400, {"code": 60200, "message": "Invalid parameter `To`", "status": 400}), 400, "can't be sent to that number"),
    ((400, {"code": 60205, "message": "SMS is not supported by landline phone number", "status": 400}), 400, "can't be sent"),
    ((403, {"code": 60238, "message": "Verification Creation Attempt blocked by Twilio", "status": 403}), 502, "(error 60238)"),
    ((500, {"message": "Internal error"}), 502, "did not accept the request."),
])
def test_twilios_reasons_for_not_texting_are_passed_on_sensibly(client, twilio, clock, answer, status, says):  # noqa: F811
    twilio.refuse_send = answer
    r = ask(client)
    assert r.status_code == status and says in r.json()["detail"], r.text
    assert rows(LoginCode) == []


def test_twilio_being_unreachable_is_reported(client, twilio, clock):  # noqa: F811
    ask(client)
    twilio.unreachable = True
    r = enter(client, "123456")
    assert r.status_code == 502 and "could not be reached" in r.json()["detail"]
    clock.tick(61)
    r = ask(client, "9123456789")
    assert r.status_code == 502 and "could not be reached" in r.json()["detail"]
    assert [row.recipient for row in rows(LoginCode)] == [E164]  # only the text that did go out is counted


def test_wrong_twilio_credentials_are_a_set_up_problem_not_a_leak(client, twilio, clock, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", "not-the-token")
    r = ask(client)
    assert r.status_code == 502 and "(error 20003)" in r.json()["detail"]
    assert "not-the-token" not in r.text and FakeTwilio.TOKEN not in r.text


def test_twilio_is_only_ever_called_over_https(client, twilio, clock, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config, "TWILIO_VERIFY_URL", "http://verify.example.com/v2")
    r = ask(client)
    assert r.status_code == 502 and "not set up correctly" in r.json()["detail"]
    assert twilio.requests == []  # the account's token never left


# ---- Accounts ----------------------------------------------------------------

def test_the_contact_number_of_a_password_account_lets_nobody_in(client, twilio, clock):  # noqa: F811
    """Anyone can type any phone number when registering, so only the number an account was
    made with by OTP is a way in."""
    registered = user_id_of(client, register(client))  # conftest registers with phone 9876543210
    r = log_in(client, twilio, clock)
    assert r.status_code == 200 and r.json()["user_id"] != registered
    assert len(rows(Registration)) == 2
    assert client.post("/api/auth/login", json={"username": "asha@example.com", "password": "secret123",
                                                "portal": "customer"}).status_code == 200


def test_a_theatre_or_admin_login_named_like_the_number_does_not_become_a_customer(client, admin_token, twilio, clock):  # noqa: F811
    client.post("/api/admin/theatres", headers=auth(admin_token), json={
        "name": "Nadam", "address": "Main Road", "place": "Adoor", "state": "Kerala", "pin": "691523",
        "username": E164, "password": "theatrepass"})
    r = log_in(client, twilio, clock)
    assert r.status_code == 409 and "theatre or admin" in r.json()["detail"]
    assert rows(Registration) == []


def test_a_phone_customer_has_no_password_and_no_email_login(client, twilio, clock):  # noqa: F811
    assert log_in(client, twilio, clock).status_code == 200
    for username in (E164, PHONE):
        assert client.post("/api/auth/login", json={"username": username, "password": NO_PASSWORD,
                                                    "portal": "customer"}).status_code == 401


# ---- Development mode: no SMS service ----------------------------------------

def test_development_mode_writes_the_otp_to_the_log_and_checks_it_itself(client, monkeypatch, clock, caplog):  # noqa: F811
    monkeypatch.setattr(config, "SMS_CODES_IN_LOG", True)
    with caplog.at_level(logging.WARNING, logger="app.phone_login"):
        assert ask(client).status_code == 200
    [code] = re.findall(r"To: \+919876543210 \| OTP: (\d{6})", caplog.text)
    assert "SMS NOT SENT" in caplog.text

    r = enter(client, another(code))
    assert r.status_code == 400 and "newest text message" in r.json()["detail"]
    r = enter(client, code)
    assert r.status_code == 200 and r.json()["name"] == "Guest 3210"
    assert enter(client, code).status_code == 400  # used up


def test_development_mode_keeps_the_five_tries_rule(client, monkeypatch, clock, caplog):  # noqa: F811
    monkeypatch.setattr(config, "SMS_CODES_IN_LOG", True)
    with caplog.at_level(logging.WARNING, logger="app.phone_login"):
        ask(client)
    [code] = re.findall(r"OTP: (\d{6})", caplog.text)
    for _ in range(5):
        assert enter(client, another(code)).status_code == 400
    r = enter(client, code)
    assert r.status_code == 400 and "Too many wrong tries" in r.json()["detail"]


def test_twilio_wins_over_development_mode_when_both_are_set(client, twilio, clock, monkeypatch, caplog):  # noqa: F811
    monkeypatch.setattr(config, "SMS_CODES_IN_LOG", True)
    with caplog.at_level(logging.WARNING, logger="app.phone_login"):
        assert ask(client).status_code == 200
    assert len(twilio.sends()) == 1 and "SMS NOT SENT" not in caplog.text
