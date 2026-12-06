"""Signing in with an external account: the OAuth 2.1 authorization code flow with PKCE.

The provider is fake_oidc.FakeProvider, wired in where the site would call Google."""
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from cryptography.hazmat.primitives import serialization
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import fake_oidc
from app import config, oauth
from app.database import engine
from app.models import Login, OAuthIdentity, Registration
from app.security import NO_PASSWORD, verify_password
from conftest import auth, book, first_day, register

REDIRECT = "http://localhost:5173/login/callback"


def install_fake(monkeypatch) -> fake_oidc.FakeProvider:
    """A fake provider for the configured issuer, answering the site's requests to it."""
    fake = fake_oidc.FakeProvider(config.OAUTH_ISSUER, config.OAUTH_CLIENT_ID, config.OAUTH_CLIENT_SECRET,
                                  config.OAUTH_REDIRECT_URIS)
    http = TestClient(fake_oidc.create_app(fake))

    def request(url, form=None, headers=None):
        response = http.post(url, data=form, headers=headers) if form is not None else http.get(url, headers=headers)
        return response.status_code, response.json()

    monkeypatch.setattr(oauth, "_request", request)
    oauth._cache.clear()
    oauth._failed.clear()
    return fake


@pytest.fixture()
def idp(monkeypatch):
    yield install_fake(monkeypatch)
    oauth._cache.clear()
    oauth._failed.clear()


def begin(idp, user=None) -> dict:
    """What the browser does first: make the PKCE verifier and nonce, and get a one-time code
    from the provider. Returns the body the callback page then posts to the site."""
    verifier, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    code = idp.authorize(fake_oidc.challenge_for(verifier), nonce, REDIRECT, user)
    return {"code": code, "code_verifier": verifier, "redirect_uri": REDIRECT, "nonce": nonce}


def sign_in(client, idp, user=None, **changes):
    return client.post("/api/auth/oauth/login", json={**begin(idp, user), **changes})


def rows(model) -> list:
    with Session(engine) as s:
        return s.scalars(select(model)).all()


# ---- The happy path ----------------------------------------------------------

def test_the_login_page_is_told_how_to_start_a_sign_in(client, idp):
    r = client.get("/api/auth/providers")
    assert r.json() == [{
        "name": "Google", "issuer": "http://localhost:9100",
        "authorization_endpoint": "http://localhost:9100/authorize",
        "client_id": "test-client-id", "scope": "openid email profile", "redirect_uris": [REDIRECT],
    }]
    assert config.OAUTH_CLIENT_SECRET not in r.text


def test_the_first_sign_in_makes_a_customer_and_later_ones_find_them(client, idp):
    r = sign_in(client, idp)
    assert r.status_code == 200, r.text
    session = r.json()
    assert set(session) == {"token", "role", "user_id", "name"}  # none of the provider's tokens
    assert (session["role"], session["name"]) == ("customer", "Asha Google")
    assert client.get("/api/auth/me", headers=auth(session["token"])).json()["name"] == "Asha Google"
    assert client.get("/api/bookings", headers=auth(session["token"])).json() == []

    again = sign_in(client, idp)
    assert again.status_code == 200 and again.json()["user_id"] == session["user_id"]

    [user], [login], [identity] = rows(Registration), rows(Login), rows(OAuthIdentity)
    assert (user.name, user.email, user.phone) == ("Asha Google", "asha.google@example.com", "")
    assert (login.username, login.password) == ("asha.google@example.com", NO_PASSWORD)
    assert (identity.issuer, identity.subject, identity.user_id) == ("http://localhost:9100", "fake-user-1", user.user_id)


def test_a_google_customer_can_book_tickets(client, venue, idp):
    token = sign_in(client, idp).json()["token"]
    day = first_day(client, venue["show_id"])
    assert book(client, token, venue["show_id"], day, "A2").status_code == 201
    tickets = client.get("/api/theatre/tickets", headers=auth(venue["theatre_token"]),
                         params={"show_time_id": venue["show_time_id"], "on": day}).json()["tickets"]
    assert [(t["viewer_name"], t["phone"], t["seat_labels"]) for t in tickets] == [("Asha Google", "", ["A2"])]


def test_people_are_told_apart_by_the_providers_id_for_them_not_by_email(client, idp):
    first = sign_in(client, idp, {"sub": "one", "email": "a@example.com", "email_verified": True, "name": "A"})
    second = sign_in(client, idp, {"sub": "two", "email": "b@example.com", "email_verified": True, "name": "B"})
    assert first.json()["user_id"] != second.json()["user_id"]
    # The person is the provider's subject, not the email: a changed email is still the same account.
    moved = sign_in(client, idp, {"sub": "one", "email": "new@example.com", "email_verified": True, "name": "A"})
    assert moved.json()["user_id"] == first.json()["user_id"]


# ---- PKCE, one-time codes and redirect addresses ----------------------------

def test_a_code_needs_the_verifier_it_was_started_with(client, idp):
    stolen = begin(idp)
    r = client.post("/api/auth/oauth/login", json={**stolen, "code_verifier": secrets.token_urlsafe(32)})
    assert r.status_code == 400 and "expired or was already used" in r.json()["detail"]
    assert rows(OAuthIdentity) == []


def test_a_code_works_once(client, idp):
    body = begin(idp)
    assert client.post("/api/auth/oauth/login", json=body).status_code == 200
    assert client.post("/api/auth/oauth/login", json=body).status_code == 400


@pytest.mark.parametrize("redirect_uri", [
    "https://evil.example/login/callback",
    REDIRECT + "/",                                      # exact match only
    REDIRECT + "?next=https://evil.example",
    "http://localhost:5173/login/callback/../../admin",
])
def test_the_redirect_address_must_be_exactly_one_of_ours(client, idp, redirect_uri):
    r = sign_in(client, idp, redirect_uri=redirect_uri)
    assert r.status_code == 400
    assert idp.token_requests == 0  # refused before the provider is asked


@pytest.mark.parametrize("change", [
    {"code_verifier": "too-short"},
    {"code_verifier": "has spaces and is otherwise long enough to be a verifier"},
    {"nonce": "short"},
    {"code": ""},
])
def test_malformed_requests_never_reach_the_provider(client, idp, change):
    assert sign_in(client, idp, **change).status_code == 422
    assert idp.token_requests == 0


# ---- Checking the ID token ---------------------------------------------------

def _unsigned(claims: dict) -> str:
    part = lambda data: fake_oidc.b64url(json.dumps(data).encode())  # noqa: E731
    return f"{part({'alg': 'none', 'typ': 'JWT'})}.{part(claims)}."


def _hmac_with_the_public_key(idp):
    """Algorithm confusion: an HS256 token "signed" with the provider's public key."""
    public_pem = idp.key.public_key().public_bytes(serialization.Encoding.PEM,
                                                   serialization.PublicFormat.SubjectPublicKeyInfo)

    def forge(claims: dict) -> str:
        part = lambda data: fake_oidc.b64url(json.dumps(data).encode())  # noqa: E731
        signed = f"{part({'alg': 'HS256', 'typ': 'JWT', 'kid': idp.key_id})}.{part(claims)}"
        return f"{signed}.{fake_oidc.b64url(hmac.new(public_pem, signed.encode(), hashlib.sha256).digest())}"

    return forge


BAD_TOKENS = {
    "made for another client": lambda idp: idp.claim_overrides.update(aud="someone-elses-client"),
    "issued by someone else": lambda idp: idp.claim_overrides.update(iss="https://evil.example"),
    "expired": lambda idp: idp.claim_overrides.update(exp=int(time.time()) - 3600),
    "issued long ago": lambda idp: idp.claim_overrides.update(iat=int(time.time()) - 3600),
    "issued in the future": lambda idp: idp.claim_overrides.update(iat=int(time.time()) + 3600),
    "authorized party is another client": lambda idp: idp.claim_overrides.update(azp="someone-elses-client"),
    "several audiences, none named": lambda idp: idp.claim_overrides.update(aud=["test-client-id", "other"]),
    "no subject": lambda idp: idp.claim_overrides.update(sub=None),
    "no expiry": lambda idp: idp.claim_overrides.update(exp=None),
    "no nonce": lambda idp: idp.claim_overrides.update(nonce=None),
    "another sign-in's nonce": lambda idp: idp.claim_overrides.update(nonce=secrets.token_urlsafe(32)),
    "signed with another key": lambda idp: setattr(idp, "forge", lambda c: idp.sign(c, key=fake_oidc.new_key())),
    "signed with an unknown key ID": lambda idp: setattr(idp, "forge", lambda c: idp.sign(c, key_id="nope")),
    "not signed (alg none)": lambda idp: setattr(idp, "forge", _unsigned),
    "HS256 with the public key as the secret": lambda idp: setattr(idp, "forge", _hmac_with_the_public_key(idp)),
    "not a token at all": lambda idp: setattr(idp, "forge", lambda c: "garbage"),
}


@pytest.mark.parametrize("problem", BAD_TOKENS)
def test_a_wrong_id_token_signs_nobody_in(client, idp, problem):
    BAD_TOKENS[problem](idp)
    r = sign_in(client, idp)
    assert r.status_code == 401, f"{problem}: {r.status_code} {r.text}"
    assert "could not be verified" in r.json()["detail"]
    assert rows(Registration) == [] and rows(OAuthIdentity) == []


def test_the_nonce_must_be_the_one_this_browser_sent(client, idp):
    assert sign_in(client, idp, nonce=secrets.token_urlsafe(32)).status_code == 401


def test_several_audiences_are_fine_when_this_client_is_the_authorized_party(client, idp):
    idp.claim_overrides.update(aud=["test-client-id", "other"], azp="test-client-id")
    assert sign_in(client, idp).status_code == 200


def test_the_provider_can_change_its_signing_key(client, idp):
    assert sign_in(client, idp).status_code == 200  # the site now holds the old key set
    idp.rotate_key()
    assert sign_in(client, idp).status_code == 200


def test_google_may_name_itself_without_https(client, monkeypatch):
    monkeypatch.setattr(config, "OAUTH_ISSUER", "https://accounts.google.com")
    idp = install_fake(monkeypatch)
    idp.claim_overrides.update(iss="accounts.google.com")
    assert sign_in(client, idp).status_code == 200
    assert rows(OAuthIdentity)[0].issuer == "https://accounts.google.com"
    idp.claim_overrides.update(iss="accounts.google.com.evil.example")
    assert sign_in(client, idp).status_code == 401
    oauth._cache.clear()


# ---- Accounts ----------------------------------------------------------------

@pytest.mark.parametrize("user", [
    {"sub": "u1", "email": "new@example.com", "email_verified": False, "name": "Unverified"},
    {"sub": "u2", "email": "new@example.com", "name": "No verified flag"},
    {"sub": "u3", "email_verified": True, "name": "No email"},
])
def test_an_unverified_email_is_not_enough(client, idp, user):
    r = sign_in(client, idp, user)
    assert r.status_code == 403 and "verified email" in r.json()["detail"]
    assert rows(Registration) == []


def test_an_existing_account_is_not_joined_just_because_the_email_matches(client, idp):
    """Anyone can register any email with a password (the site does not verify emails), so a
    matching email proves nothing about who owns the existing account."""
    register(client, email="asha.google@example.com")
    r = sign_in(client, idp)
    assert r.status_code == 409 and "already exists" in r.json()["detail"]
    assert rows(OAuthIdentity) == [] and len(rows(Registration)) == 1
    assert client.post("/api/auth/login", json={"username": "asha.google@example.com", "password": "secret123",
                                                "portal": "customer"}).status_code == 200


def test_a_google_account_has_no_password_and_keeps_its_email(client, idp):
    assert sign_in(client, idp).status_code == 200
    for password in ("!", "password", NO_PASSWORD):
        assert client.post("/api/auth/login", json={"username": "asha.google@example.com", "password": password,
                                                    "portal": "customer"}).status_code == 401
    r = client.post("/api/auth/register", json={
        "name": "Squatter", "email": "asha.google@example.com", "phone": "9876543210", "age": 30,
        "gender": "Other", "password": "secret123"})
    assert r.status_code == 409
    assert not verify_password("!", NO_PASSWORD) and not verify_password("", NO_PASSWORD)


def test_a_long_or_missing_name_still_makes_an_account(client, idp):
    r = sign_in(client, idp, {"sub": "long", "email": "long@example.com", "email_verified": True, "name": "N" * 80})
    assert r.status_code == 200 and r.json()["name"] == "N" * 50
    r = sign_in(client, idp, {"sub": "anon", "email": "nameless@example.com", "email_verified": "true"})
    assert r.status_code == 200 and r.json()["name"] == "nameless"


# ---- When it is switched off, or the provider is in trouble ------------------

def test_there_is_no_external_sign_in_until_it_is_set_up(client, idp, monkeypatch):
    monkeypatch.setattr(config, "OAUTH_CLIENT_SECRET", "")
    assert client.get("/api/auth/providers").json() == []
    assert sign_in(client, idp).status_code == 404
    assert idp.token_requests == 0


def test_a_provider_that_cannot_be_reached_is_reported_and_not_asked_again_at_once(client, idp, monkeypatch):
    calls = []

    def down(url, form=None, headers=None):
        calls.append(url)
        raise oauth._NoAnswer("connection refused")

    monkeypatch.setattr(oauth, "_request", down)
    assert client.get("/api/auth/providers").json() == []
    r = sign_in(client, idp)
    assert r.status_code == 502 and "Could not reach Google" in r.json()["detail"]
    assert calls == ["http://localhost:9100/.well-known/openid-configuration"]  # asked once, then remembered


def test_a_wrong_client_secret_is_reported_as_a_set_up_problem(client, idp, monkeypatch):
    monkeypatch.setattr(config, "OAUTH_CLIENT_SECRET", "not-the-secret")
    r = sign_in(client, idp)
    assert r.status_code == 502 and "(invalid_client)" in r.json()["detail"]
    assert "not-the-secret" not in r.text


@pytest.mark.parametrize("overrides", [
    {"code_challenge_methods_supported": None},              # no PKCE at all
    {"code_challenge_methods_supported": ["plain"]},         # only the weak method
    {"issuer": "https://someone-else.example"},              # metadata for another issuer
    {"token_endpoint": "http://plain-http.example/token"},   # not https
    {"jwks_uri": "file:///etc/passwd"},
])
def test_a_provider_that_does_not_measure_up_is_not_used(client, idp, overrides):
    idp.metadata_overrides.update(overrides)
    assert client.get("/api/auth/providers").json() == []
    oauth._failed.clear()
    assert sign_in(client, idp).status_code == 502
    assert idp.token_requests == 0


def test_the_secret_can_go_in_the_form_when_the_provider_does_not_take_basic(client, idp):
    idp.metadata_overrides.update(token_endpoint_auth_methods_supported=["client_secret_post"])
    assert sign_in(client, idp).status_code == 200


def test_only_https_or_this_machine_is_ever_contacted():
    for url in ("https://accounts.google.com/o/oauth2/v2/auth", "http://localhost:9100/token", "http://127.0.0.1:9100/jwks"):
        assert oauth._is_safe_url(url), url
    for url in ("http://accounts.google.com/token", "file:///etc/passwd", "ftp://example.com/x", "//example.com", "", None):
        assert not oauth._is_safe_url(url), url


# ---- The HTTP helper itself, against a real local server ---------------------

class _Handler(BaseHTTPRequestHandler):
    hits: list = []

    def _send(self, status, body: bytes, content_type="application/json", **headers):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        _Handler.hits.append(self.path)
        if self.path == "/ok":
            self._send(200, b'{"hello": "world"}')
        elif self.path == "/error":
            self._send(400, b'{"error": "invalid_grant"}')
        elif self.path == "/moved":
            self._send(302, b"", Location=f"http://127.0.0.1:{self.server.server_port}/ok")
        elif self.path == "/html":
            self._send(200, b"<html>not json</html>", content_type="text/html")
        elif self.path == "/list":
            self._send(200, b"[1, 2]")
        else:
            self._send(200, b'{"padding": "' + b"x" * 1_100_000 + b'"}')

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        echo = {"body": self.rfile.read(length).decode(), "type": self.headers["Content-Type"],
                "authorization": self.headers.get("Authorization")}
        self._send(200, json.dumps(echo).encode())

    def log_message(self, *args):
        pass


@pytest.fixture()
def local_server():
    _Handler.hits = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_the_http_helper_reads_json_answers_and_refuses_the_rest(local_server):
    assert oauth._request(f"{local_server}/ok") == (200, {"hello": "world"})
    assert oauth._request(f"{local_server}/error") == (400, {"error": "invalid_grant"})  # errors keep their body

    status, echo = oauth._request(f"{local_server}/post", form={"code": "a b&c", "grant_type": "authorization_code"},
                                  headers={"Authorization": "Basic abc"})
    assert status == 200 and echo == {"body": "code=a+b%26c&grant_type=authorization_code",
                                      "type": "application/x-www-form-urlencoded", "authorization": "Basic abc"}

    for path in ("/html", "/list", "/huge"):
        with pytest.raises(oauth._NoAnswer):
            oauth._request(f"{local_server}{path}")

    _Handler.hits.clear()
    with pytest.raises(oauth._NoAnswer):
        oauth._request(f"{local_server}/moved")
    assert _Handler.hits == ["/moved"]  # the redirect was not followed

    dead = local_server.rsplit(":", 1)[0] + ":9"  # nothing listens on the discard port
    with pytest.raises(oauth._NoAnswer):
        oauth._request(f"{dead}/ok")
