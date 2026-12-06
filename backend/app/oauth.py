"""Signing in through an OpenID Connect provider (Google by default).

The site follows OAuth 2.1: the authorization code flow with PKCE, and nothing else.

1. The login page makes a random `state`, `nonce` and PKCE code verifier, keeps them in the
   browser tab, and sends the browser to the provider with the verifier's SHA-256 hash (the
   code challenge). See frontend/src/oauth.js.
2. After the person signs in, the provider sends the browser back to the site's
   /login/callback page with a one-time code.
3. That page checks `state` and posts the code and the verifier to POST /api/auth/oauth/login.
   This module swaps them for the provider's ID token, server to server and with the client
   secret, checks the token, and says who signed in.

The provider's tokens never reach the browser, and the site's own login token never travels
in a URL. There is no implicit flow and no password grant, and the browser may be sent back
only to the exact addresses in OAUTH_REDIRECT_URIS.
"""
import base64
import http.client
import json
import logging
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

import jwt
from fastapi import HTTPException

from . import config

log = logging.getLogger(__name__)

SCOPE = "openid email profile"
ID_TOKEN_ALGORITHMS = ["RS256"]  # asymmetric only: never "none" or a shared-secret algorithm
_TIMEOUT = 10  # seconds, for each request to the provider
_MAX_BODY = 1_000_000  # bytes of an answer from the provider
_CACHE_SECONDS = 3600  # how long the provider's metadata and signing keys are kept
_RETRY_AFTER = 30  # after a failed metadata request, seconds before asking again
_LEEWAY = 60  # seconds of clock difference to allow
_MAX_TOKEN_AGE = 600  # seconds: an older ID token was not made for this sign-in
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class Provider:
    name: str
    issuer: str
    client_id: str
    client_secret: str


@dataclass(frozen=True)
class Identity:
    """Who signed in, as vouched for by the provider. `issuer` and `subject` together name
    the person for good; the rest is what the provider says about them today."""

    issuer: str
    subject: str
    email: str
    email_verified: bool
    name: str


def provider() -> Provider | None:
    """The configured provider, or None while external sign-in is switched off."""
    if not (config.OAUTH_CLIENT_ID and config.OAUTH_CLIENT_SECRET):
        return None
    return Provider(config.OAUTH_PROVIDER_NAME, config.OAUTH_ISSUER, config.OAUTH_CLIENT_ID,
                    config.OAUTH_CLIENT_SECRET)


def public_info() -> list[dict]:
    """What the login page needs to start a sign-in: nothing secret. Empty when external
    sign-in is switched off or the provider cannot be reached."""
    p = provider()
    if p is None:
        return []
    try:
        metadata = _discovery(p)
    except HTTPException:
        return []
    return [{
        "name": p.name,
        "issuer": p.issuer,
        "authorization_endpoint": metadata["authorization_endpoint"],
        "client_id": p.client_id,
        "scope": SCOPE,
        "redirect_uris": config.OAUTH_REDIRECT_URIS,
    }]


def sign_in(code: str, code_verifier: str, redirect_uri: str, nonce: str) -> Identity:
    """Finish a sign-in: trade the one-time code for an ID token and check it."""
    p = provider()
    if p is None:
        raise HTTPException(404, "Signing in with an external account is not set up on this site")
    if redirect_uri not in config.OAUTH_REDIRECT_URIS:  # exact match, as OAuth 2.1 requires
        raise HTTPException(400, "Sign-in was started from an address this site does not allow")
    claims = _verify_id_token(p, _exchange_code(p, code, code_verifier, redirect_uri), nonce)
    email, name = claims.get("email"), claims.get("name")
    return Identity(
        issuer=p.issuer,
        subject=claims["sub"],
        email=email.strip().lower() if isinstance(email, str) else "",
        email_verified=claims.get("email_verified") in (True, "true"),
        name=name.strip() if isinstance(name, str) else "",
    )


# ---- Errors ------------------------------------------------------------------

def _unreachable(p: Provider, detail: object) -> HTTPException:
    log.warning("Sign-in with %s: no usable answer from the provider (%s)", p.name, detail)
    return HTTPException(502, f"Could not reach {p.name} to finish signing in. Please try again in a moment.")


def _unverified(p: Provider, detail: object) -> HTTPException:
    log.warning("Sign-in with %s: the ID token was rejected (%s)", p.name, detail)
    return HTTPException(401, f"The sign-in with {p.name} could not be verified. Please try again.")


# ---- Talking to the provider -------------------------------------------------

class _NoAnswer(Exception):
    """The provider did not give an answer this module can use."""


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """The provider's endpoints answer directly, so a redirect is treated as an error."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(_NoRedirects)


def _is_safe_url(url: object) -> bool:
    """https, or plain http on this machine only (a test provider)."""
    if not isinstance(url, str):
        return False
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in _LOCAL_HOSTS)


def _request(url: str, form: dict | None = None, headers: dict | None = None) -> tuple[int, dict]:
    """GET `url`, or POST `form` to it, and return (status, JSON object)."""
    data = urllib.parse.urlencode(form).encode("ascii") if form is not None else None
    request = urllib.request.Request(url, data=data, headers={"Accept": "application/json", **(headers or {})})
    try:
        try:
            with _opener.open(request, timeout=_TIMEOUT) as response:
                status, raw = response.status, response.read(_MAX_BODY + 1)
        except urllib.error.HTTPError as answer:  # 4xx and 5xx answers still carry a JSON body
            with answer:
                status, raw = answer.code, answer.read(_MAX_BODY + 1)
    except (OSError, http.client.HTTPException) as exc:
        raise _NoAnswer(f"{type(exc).__name__}: {exc}") from exc
    if len(raw) > _MAX_BODY:
        raise _NoAnswer(f"HTTP {status} with an answer over {_MAX_BODY} bytes")
    try:
        body = json.loads(raw)
    except ValueError as exc:
        raise _NoAnswer(f"HTTP {status} without JSON") from exc
    if not isinstance(body, dict):
        raise _NoAnswer(f"HTTP {status} with JSON that is not an object")
    return status, body


_cache: dict[tuple, tuple[float, dict]] = {}
_failed: dict[tuple, tuple[float, HTTPException]] = {}


def _cached(key: tuple, load) -> dict:
    """`load()`, kept for an hour. A failure is remembered for half a minute, so a provider
    that is down is not asked again by every visitor to the login page."""
    now = time.monotonic()
    hit = _cache.get(key)
    if hit and now - hit[0] < _CACHE_SECONDS:
        return hit[1]
    failure = _failed.get(key)
    if failure and now - failure[0] < _RETRY_AFTER:
        raise failure[1]
    try:
        value = load()
    except HTTPException as exc:
        _failed[key] = (now, exc)
        raise
    _cache[key] = (now, value)
    _failed.pop(key, None)
    return value


def _get_json(p: Provider, url: object, what: str) -> dict:
    if not _is_safe_url(url):
        raise _unreachable(p, f"{what} is not an https address: {url!r}")
    try:
        status, body = _request(url)
    except _NoAnswer as exc:
        raise _unreachable(p, f"{what}: {exc}") from exc
    if status != 200:
        raise _unreachable(p, f"{what}: HTTP {status}")
    return body


def _discovery(p: Provider) -> dict:
    """The provider's OpenID Connect metadata: where its endpoints and signing keys are."""
    def load() -> dict:
        metadata = _get_json(p, p.issuer.rstrip("/") + "/.well-known/openid-configuration", "metadata")
        if metadata.get("issuer") != p.issuer:
            raise _unreachable(p, f"metadata is for issuer {metadata.get('issuer')!r}, not {p.issuer!r}")
        for name in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
            if not _is_safe_url(metadata.get(name)):
                raise _unreachable(p, f"metadata has no https {name}")
        if "S256" not in (metadata.get("code_challenge_methods_supported") or []):
            raise _unreachable(p, "the provider does not offer PKCE (S256), which this site requires")
        return metadata

    return _cached(("metadata", p.issuer), load)


def _signing_key(p: Provider, jwks_uri: str, key_id: str | None):
    """The provider's public key that signed a token. Providers change their keys every so
    often, so an unknown key ID is looked for once more in a fresh copy of the key set."""
    def load() -> dict:
        key_set = _get_json(p, jwks_uri, "signing keys")
        if not isinstance(key_set.get("keys"), list):
            raise _unreachable(p, "signing keys: no key list")
        return key_set

    for fresh in (False, True):
        if fresh:
            _cache.pop(("keys", jwks_uri), None)
        keys = [k for k in _cached(("keys", jwks_uri), load)["keys"]
                if isinstance(k, dict) and k.get("use", "sig") == "sig"]
        if key_id is not None:
            keys = [k for k in keys if k.get("kid") == key_id]
        if len(keys) == 1:
            try:
                return jwt.PyJWK.from_dict(keys[0]).key
            except jwt.PyJWTError as exc:
                raise _unverified(p, f"unusable signing key: {exc}") from exc
    raise _unverified(p, f"no signing key with ID {key_id!r}")


def _exchange_code(p: Provider, code: str, code_verifier: str, redirect_uri: str) -> str:
    """Trade the one-time code for the provider's ID token. The provider checks that the code
    verifier matches the challenge the browser sent when the sign-in began (PKCE)."""
    metadata = _discovery(p)
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
            "code_verifier": code_verifier}
    headers = {}
    # HTTP Basic is the default way for a client to prove who it is; use the form only for
    # providers that do not take Basic.
    if "client_secret_basic" in (metadata.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]):
        pair = f"{urllib.parse.quote_plus(p.client_id)}:{urllib.parse.quote_plus(p.client_secret)}"
        headers["Authorization"] = "Basic " + base64.b64encode(pair.encode("ascii")).decode("ascii")
    else:
        form |= {"client_id": p.client_id, "client_secret": p.client_secret}

    try:
        status, body = _request(metadata["token_endpoint"], form=form, headers=headers)
    except _NoAnswer as exc:
        raise _unreachable(p, f"token endpoint: {exc}") from exc
    if status == 200 and isinstance(body.get("id_token"), str):
        return body["id_token"]

    error = body.get("error") if isinstance(body.get("error"), str) else ""
    if status == 400 and error == "invalid_grant":  # wrong, expired or already used code, or wrong verifier
        raise HTTPException(400, "This sign-in attempt has expired or was already used. Please try again.")
    # Anything else is a set-up problem (wrong client ID or secret, unregistered redirect address)
    # or the provider failing. The standard error code is safe to show and tells which.
    log.warning("Sign-in with %s: token endpoint answered HTTP %s %s (%s)", p.name, status, error,
                body.get("error_description", ""))
    shown = f" ({error})" if error.replace("_", "").isalnum() and len(error) <= 40 else ""
    raise HTTPException(502, f"{p.name} did not accept the sign-in{shown}. Please try again later.")


def _verify_id_token(p: Provider, id_token: str, nonce: str) -> dict:
    """Check that the ID token was signed by the provider, for this site, for this sign-in,
    just now. Returns its claims."""
    metadata = _discovery(p)
    try:
        header = jwt.get_unverified_header(id_token)
    except jwt.PyJWTError as exc:
        raise _unverified(p, f"not a signed token: {exc}") from exc
    if header.get("alg") not in ID_TOKEN_ALGORITHMS:
        raise _unverified(p, f"signed with {header.get('alg')!r}, not one of {ID_TOKEN_ALGORITHMS}")
    key = _signing_key(p, metadata["jwks_uri"], header.get("kid"))
    try:
        claims = jwt.decode(id_token, key, algorithms=ID_TOKEN_ALGORITHMS, audience=p.client_id,
                            leeway=_LEEWAY, options={"require": ["iss", "sub", "aud", "exp", "iat"]})
    except jwt.PyJWTError as exc:
        raise _unverified(p, f"{type(exc).__name__}: {exc}") from exc

    # Google's tokens may name the issuer with or without "https://".
    issuers = {p.issuer, "accounts.google.com"} if p.issuer == "https://accounts.google.com" else {p.issuer}
    if claims["iss"] not in issuers:
        raise _unverified(p, f"issued by {claims['iss']!r}")
    audience = claims["aud"]
    if "azp" in claims and claims["azp"] != p.client_id:
        raise _unverified(p, f"made for another client ({claims['azp']!r})")
    if isinstance(audience, list) and len(audience) > 1 and claims.get("azp") != p.client_id:
        raise _unverified(p, "made for several clients without naming this one")
    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not secrets.compare_digest(token_nonce.encode(), nonce.encode()):
        raise _unverified(p, "the nonce is not the one this browser sent")
    if time.time() - claims["iat"] > _MAX_TOKEN_AGE + _LEEWAY:
        raise _unverified(p, "issued too long ago")
    if not isinstance(claims["sub"], str) or not claims["sub"] or len(claims["sub"]) > 255:
        raise _unverified(p, "no usable subject")
    return claims
