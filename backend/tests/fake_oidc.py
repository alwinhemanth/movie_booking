"""A stand-in OpenID Connect provider for tests. It follows the same protocol as Google:
metadata, an authorization endpoint that insists on PKCE, a token endpoint, RS256-signed ID
tokens and a key set.

The unit tests drive it in-process (see test_oauth.py). For a browser test it can run as a
server; it then shows a consent page in place of a real sign-in:

    python -m uvicorn tests.fake_oidc:app --port 9100

It signs in anybody as anybody, so it must never be reachable by real users.
"""
import base64
import hashlib
import html
import json
import os
import secrets
import time
from urllib.parse import unquote_plus, urlencode

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

DEFAULT_USER = {"sub": "fake-user-1", "email": "asha.google@example.com", "email_verified": True,
                "name": "Asha Google"}


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def challenge_for(code_verifier: str) -> str:
    """The PKCE code challenge (S256) of a code verifier."""
    return b64url(hashlib.sha256(code_verifier.encode("ascii")).digest())


def new_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


_shared_key = None


def _default_key():
    global _shared_key  # making an RSA key is slow, so the tests share one
    if _shared_key is None:
        _shared_key = new_key()
    return _shared_key


class FakeProvider:
    def __init__(self, issuer: str, client_id: str, client_secret: str, redirect_uris: list[str]):
        self.issuer = issuer
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uris = redirect_uris
        self.key = _default_key()
        self.key_id = "fake-key-1"
        self.codes: dict[str, dict] = {}
        self.token_requests = 0  # how often the token endpoint was called
        # For tests of a provider that misbehaves:
        self.claim_overrides: dict = {}  # ID token claims to change; None takes a claim out
        self.forge = None  # forge(claims) -> token, in place of honest signing
        self.metadata_overrides: dict = {}  # metadata to change; None takes an entry out

    # ---- What a provider publishes ----

    def metadata(self) -> dict:
        base = self.issuer.rstrip("/")
        document = {
            "issuer": self.issuer,
            "authorization_endpoint": f"{base}/authorize",
            "token_endpoint": f"{base}/token",
            "jwks_uri": f"{base}/jwks",
            "response_types_supported": ["code"],
            "subject_types_supported": ["public"],
            "id_token_signing_alg_values_supported": ["RS256"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["client_secret_basic", "client_secret_post"],
        }
        return _changed(document, self.metadata_overrides)

    def jwks(self) -> dict:
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        return {"keys": [{**public, "kid": self.key_id, "use": "sig", "alg": "RS256"}]}

    def rotate_key(self) -> None:
        self.key, self.key_id = new_key(), f"fake-key-{secrets.token_hex(4)}"

    # ---- The authorization endpoint, once the person has agreed ----

    def authorize(self, code_challenge: str, nonce: str, redirect_uri: str, user: dict | None = None) -> str:
        """A one-time code, tied to the client, the redirect address and the PKCE challenge."""
        code = secrets.token_urlsafe(24)
        self.codes[code] = {"client_id": self.client_id, "redirect_uri": redirect_uri,
                            "code_challenge": code_challenge, "nonce": nonce, "user": user or DEFAULT_USER}
        return code

    # ---- The token endpoint ----

    def redeem(self, form: dict, basic: tuple[str, str] | None) -> tuple[int, dict]:
        self.token_requests += 1
        client = basic or (form.get("client_id", ""), form.get("client_secret", ""))
        if client != (self.client_id, self.client_secret):
            return 401, {"error": "invalid_client", "error_description": "The client is not known."}
        if form.get("grant_type") != "authorization_code":
            return 400, {"error": "unsupported_grant_type"}
        grant = self.codes.pop(form.get("code", ""), None)  # a code works once, right or wrong
        if (grant is None or grant["redirect_uri"] != form.get("redirect_uri")
                or challenge_for(form.get("code_verifier", "")) != grant["code_challenge"]):
            return 400, {"error": "invalid_grant", "error_description": "Bad code or code verifier."}
        return 200, {"access_token": secrets.token_urlsafe(16), "token_type": "Bearer", "expires_in": 3600,
                     "id_token": self.id_token(grant)}

    def id_token(self, grant: dict) -> str:
        now = int(time.time())
        claims = _changed({"iss": self.issuer, "aud": self.client_id, "iat": now, "exp": now + 3600,
                           "nonce": grant["nonce"], **grant["user"]}, self.claim_overrides)
        return self.forge(claims) if self.forge else self.sign(claims)

    def sign(self, claims: dict, key=None, key_id: str | None = None) -> str:
        return jwt.encode(claims, key or self.key, algorithm="RS256", headers={"kid": key_id or self.key_id})


def _changed(original: dict, overrides: dict) -> dict:
    merged = {**original, **overrides}
    return {k: v for k, v in merged.items() if v is not None}


def create_app(provider: FakeProvider) -> FastAPI:
    app = FastAPI(title="Fake OpenID Connect provider (tests only)")

    @app.get("/.well-known/openid-configuration")
    def metadata():
        return provider.metadata()

    @app.get("/jwks")
    def jwks():
        return provider.jwks()

    def known_client(client_id: str, redirect_uri: str) -> bool:
        return client_id == provider.client_id and redirect_uri in provider.redirect_uris  # exact match

    def back(redirect_uri: str, **params) -> RedirectResponse:
        return RedirectResponse(f"{redirect_uri}?{urlencode(params)}", status_code=303)

    @app.get("/authorize", response_class=HTMLResponse)
    def authorize(response_type: str = "", client_id: str = "", redirect_uri: str = "", scope: str = "",
                  state: str = "", nonce: str = "", code_challenge: str = "", code_challenge_method: str = ""):
        # An unknown client or redirect address is shown an error here and never redirected to.
        if not known_client(client_id, redirect_uri):
            return HTMLResponse("<h1>Error 400: redirect_uri_mismatch</h1>", status_code=400)
        if response_type != "code":
            return back(redirect_uri, error="unsupported_response_type", state=state)
        if "openid" not in scope.split():
            return back(redirect_uri, error="invalid_scope", state=state)
        if code_challenge_method != "S256" or not 43 <= len(code_challenge) <= 128:  # OAuth 2.1: PKCE is required
            return back(redirect_uri, error="invalid_request", state=state)
        hidden = "".join(
            f'<input type="hidden" name="{name}" value="{html.escape(value, quote=True)}">'
            for name, value in {"client_id": client_id, "redirect_uri": redirect_uri, "state": state,
                                "nonce": nonce, "code_challenge": code_challenge}.items())
        return f"""<!doctype html><title>Fake sign-in (tests only)</title>
<h1>Fake sign-in provider</h1>
<p>For tests only. Choose who to sign in as.</p>
<form method="post" action="authorize">{hidden}
  <p><label>Email <input name="email" value="{html.escape(DEFAULT_USER['email'], quote=True)}"></label></p>
  <p><label>Name <input name="name" value="{html.escape(DEFAULT_USER['name'], quote=True)}"></label></p>
  <button name="decision" value="allow">Allow</button>
  <button name="decision" value="deny">Deny</button>
</form>"""

    @app.post("/authorize")
    def decide(decision: str = Form(...), client_id: str = Form(...), redirect_uri: str = Form(...),
               state: str = Form(""), nonce: str = Form(""), code_challenge: str = Form(...),
               email: str = Form(...), name: str = Form("")):
        if not known_client(client_id, redirect_uri):
            return HTMLResponse("<h1>Error 400: redirect_uri_mismatch</h1>", status_code=400)
        if decision != "allow":
            return back(redirect_uri, error="access_denied", state=state)
        user = {"sub": "fake-" + hashlib.sha256(email.lower().encode()).hexdigest()[:16], "email": email,
                "email_verified": True, "name": name}
        code = provider.authorize(code_challenge, nonce, redirect_uri, user)
        return back(redirect_uri, code=code, state=state, iss=provider.issuer)

    @app.post("/token")
    async def token(request: Request):
        form = {k: str(v) for k, v in (await request.form()).items()}
        basic = None
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("basic "):
            client_id, _, client_secret = base64.b64decode(authorization[6:]).decode().partition(":")
            basic = (unquote_plus(client_id), unquote_plus(client_secret))
        status, body = provider.redeem(form, basic)
        return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})

    return app


# The server for browser tests, set up from environment variables.
provider = FakeProvider(
    issuer=os.getenv("FAKE_OIDC_ISSUER", "http://localhost:9100"),
    client_id=os.getenv("FAKE_OIDC_CLIENT_ID", "test-client-id"),
    client_secret=os.getenv("FAKE_OIDC_CLIENT_SECRET", "test-client-secret"),
    redirect_uris=os.getenv("FAKE_OIDC_REDIRECT_URIS", "http://localhost:5173/login/callback").split(","),
)
app = create_app(provider)
