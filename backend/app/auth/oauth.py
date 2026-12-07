from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from urllib.parse import urlencode

from app.core.config import get_settings

DEFAULT_REDIRECT_URI = "http://localhost:5173/oauth/callback"
ALLOWED_REDIRECT_URIS = frozenset(
    {
        DEFAULT_REDIRECT_URI,
        "http://127.0.0.1:5173/oauth/callback",
    }
)
STATE_TTL_SECONDS = 600
PROVIDERS = ("github", "google")


def allowed_redirect_uris() -> frozenset[str]:
    settings = get_settings()
    uris = set(ALLOWED_REDIRECT_URIS)
    if settings.frontend_oauth_callback_url:
        uris.add(settings.frontend_oauth_callback_url)
    for origin in settings.cors_origin_list:
        uris.add(f"{origin.rstrip('/')}/oauth/callback")
    return frozenset(uris)


def resolve_redirect_uri(candidate: str | None) -> str:
    """Return a validated frontend callback URL."""
    redirect_uri = candidate or get_settings().frontend_oauth_callback_url
    if redirect_uri not in allowed_redirect_uris():
        raise ValueError("Invalid redirect_uri")
    return redirect_uri


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _signature(body: str) -> str:
    return hmac.new(
        get_settings().secret_key.encode("utf-8"),
        body.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()


def create_state(provider: str, redirect_uri: str) -> str:
    """Create a short-lived HMAC-signed state carrying the validated redirect URI."""
    payload = {"p": provider, "r": redirect_uri, "t": int(time.time())}
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return f"{body}.{_signature(body)}"


def verify_state(state: str | None, provider: str) -> str | None:
    """Return the redirect URI from a valid state, or None."""
    if not state or "." not in state:
        return None
    body, supplied = state.split(".", 1)
    if not hmac.compare_digest(supplied, _signature(body)):
        return None
    try:
        payload = json.loads(_b64decode(body).decode("utf-8"))
        if payload.get("p") != provider:
            return None
        if abs(time.time() - int(payload["t"])) > STATE_TTL_SECONDS:
            return None
        return resolve_redirect_uri(str(payload["r"]))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


def provider_credentials(provider: str) -> tuple[str, str]:
    settings = get_settings()
    if provider == "github":
        cid = settings.github_client_id or os.getenv("GITHUB_CLIENT_ID", "").strip()
        csec = settings.github_client_secret or os.getenv("GITHUB_CLIENT_SECRET", "").strip()
        return cid, csec
    if provider == "google":
        cid = settings.google_client_id or os.getenv("GOOGLE_CLIENT_ID", "").strip()
        csec = settings.google_client_secret or os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
        return cid, csec
    raise ValueError("Unsupported OAuth provider")


def get_configured_providers() -> dict[str, bool]:
    """Report which OAuth providers have client credentials configured."""
    result: dict[str, bool] = {}
    for name in PROVIDERS:
        cid, csec = provider_credentials(name)
        result[name] = bool(cid and csec)
    return result


def callback_url(provider: str, backend_base: str | None = None) -> str:
    base = (
        backend_base
        or os.getenv("OAUTH_BACKEND_BASE_URL", "http://localhost:8000")
    ).rstrip("/")
    return f"{base}/api/auth/oauth/{provider}/callback"


def authorization_url(
    provider: str,
    client_id: str,
    state: str,
    backend_base: str | None = None,
) -> str:
    params: dict[str, str] = {
        "client_id": client_id,
        "redirect_uri": callback_url(provider, backend_base=backend_base),
        "state": state,
    }
    if provider == "github":
        params["scope"] = "read:user user:email"
        return f"https://github.com/login/oauth/authorize?{urlencode(params)}"
    params.update(
        {
            "response_type": "code",
            "scope": "openid email profile",
        }
    )
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"
