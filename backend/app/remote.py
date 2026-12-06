"""Asking another service something over HTTPS and getting JSON back: the sign-in provider
(app/oauth.py) and the SMS service (app/phone_login.py).

Careful by default: https only (plain http is allowed to this machine, for tests), redirects
are not followed, and an answer has to be a JSON object of a sensible size.
"""
import http.client
import json
import urllib.error
import urllib.parse
import urllib.request

_TIMEOUT = 10  # seconds, for each request
_MAX_BODY = 1_000_000  # bytes of an answer
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class NoAnswer(Exception):
    """The other service did not give an answer that can be used."""


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """These services answer directly, so a redirect is treated as an error."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(_NoRedirects)


def is_safe_url(url: object) -> bool:
    """https, or plain http on this machine only (a test service)."""
    if not isinstance(url, str):
        return False
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in _LOCAL_HOSTS)


def request_json(url: str, form: dict | None = None, headers: dict | None = None) -> tuple[int, dict]:
    """GET `url`, or POST `form` to it, and return (status, JSON object). Raises NoAnswer."""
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
        raise NoAnswer(f"{type(exc).__name__}: {exc}") from exc
    if len(raw) > _MAX_BODY:
        raise NoAnswer(f"HTTP {status} with an answer over {_MAX_BODY} bytes")
    try:
        body = json.loads(raw)
    except ValueError as exc:
        raise NoAnswer(f"HTTP {status} without JSON") from exc
    if not isinstance(body, dict):
        raise NoAnswer(f"HTTP {status} with JSON that is not an object")
    return status, body
