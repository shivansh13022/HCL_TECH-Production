"""OAuth2 controller for Google and GitHub login."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode

from dotenv import load_dotenv
from fastapi import HTTPException, status
import httpx
import jwt

from app.core.config import get_settings

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent
load_dotenv(_REPO_ROOT / ".env", override=False)
load_dotenv(_BACKEND_DIR / ".env", override=False)

OAuthProvider = Literal["google", "github"]


def _get_provider_config(provider: OAuthProvider) -> dict[str, str]:
    backend_base = os.getenv("OAUTH_BACKEND_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    callback_url = f"{backend_base}/api/auth/oauth/{provider}/callback"

    if provider == "google":
        client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
        client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
        return {
            "client_id": client_id,
            "client_secret": client_secret,
            "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
            "token_url": "https://oauth2.googleapis.com/token",
            "userinfo_url": "https://www.googleapis.com/oauth2/v2/userinfo",
            "scope": "openid email profile",
            "callback_url": callback_url,
        }

    if provider == "github":
        client_id = os.getenv("GITHUB_CLIENT_ID", "").strip()
        client_secret = os.getenv("GITHUB_CLIENT_SECRET", "").strip()
        return {
            "client_id": client_id,
            "client_secret": client_secret,
            "authorize_url": "https://github.com/login/oauth/authorize",
            "token_url": "https://github.com/login/oauth/access_token",
            "userinfo_url": "https://api.github.com/user",
            "scope": "read:user user:email",
            "callback_url": callback_url,
        }

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported provider: {provider}")


def get_configured_providers() -> dict[str, bool]:
    """Report which OAuth providers have client credentials configured."""
    result: dict[str, bool] = {}
    for name in ("google", "github"):
        cfg = _get_provider_config(name)
        result[name] = bool(cfg["client_id"] and cfg["client_secret"])
    return result


def _create_state_token(provider: OAuthProvider) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "purpose": "oauth_state",
        "provider": provider,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def _verify_state_token(state: str, expected_provider: OAuthProvider) -> None:
    settings = get_settings()
    try:
        payload = jwt.decode(state, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state parameter.",
        ) from exc

    if payload.get("purpose") != "oauth_state" or payload.get("provider") != expected_provider:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth state mismatch.",
        )


def build_authorize_url(provider: OAuthProvider) -> str:
    """Build the provider redirect URL for initiating OAuth login."""
    cfg = _get_provider_config(provider)
    if not cfg["client_id"] or not cfg["client_secret"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{provider.title()} OAuth is not configured. Set {provider.upper()}_CLIENT_ID and {provider.upper()}_CLIENT_SECRET in .env.",
        )

    params: dict[str, str] = {
        "client_id": cfg["client_id"],
        "redirect_uri": cfg["callback_url"],
        "scope": cfg["scope"],
        "state": _create_state_token(provider),
        "response_type": "code",
    }
    if provider == "google":
        params["access_type"] = "offline"
        params["prompt"] = "select_account"

    return f"{cfg['authorize_url']}?{urlencode(params)}"


async def exchange_code_for_profile(provider: OAuthProvider, code: str, state: str) -> dict[str, str]:
    """Validate state, exchange OAuth code for an access token, and return normalized user info."""
    _verify_state_token(state, provider)
    cfg = _get_provider_config(provider)

    if not cfg["client_id"] or not cfg["client_secret"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{provider.title()} OAuth credentials are missing.",
        )

    async with httpx.AsyncClient(timeout=15.0) as client:
        token_headers = {"Accept": "application/json"}
        token_data = {
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "code": code,
            "redirect_uri": cfg["callback_url"],
        }
        if provider == "google":
            token_data["grant_type"] = "authorization_code"

        token_resp = await client.post(cfg["token_url"], data=token_data, headers=token_headers)
        if token_resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Failed to exchange {provider} authorization code.",
            )

        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"{provider.title()} did not return an access token.",
            )

        auth_headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}
        user_resp = await client.get(cfg["userinfo_url"], headers=auth_headers)
        if user_resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Failed to fetch user profile from {provider}.",
            )
        profile = user_resp.json()

        if provider == "google":
            email = profile.get("email", "")
            provider_id = str(profile.get("id", ""))
            preferred_username = (profile.get("name") or email.split("@")[0] or "google_user").replace(" ", "_")
            avatar_url = profile.get("picture", "")
        else:
            provider_id = str(profile.get("id", ""))
            preferred_username = profile.get("login") or "github_user"
            avatar_url = profile.get("avatar_url", "")
            email = profile.get("email") or ""

            if not email:
                emails_resp = await client.get("https://api.github.com/user/emails", headers=auth_headers)
                if emails_resp.status_code == 200:
                    for item in emails_resp.json():
                        if item.get("primary") and item.get("verified"):
                            email = item.get("email", "")
                            break
                    if not email and emails_resp.json():
                        email = emails_resp.json()[0].get("email", "")

        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not retrieve a verified email address from {provider}.",
            )

        return {
            "provider": provider,
            "provider_id": provider_id,
            "email": email,
            "preferred_username": preferred_username,
            "avatar_url": avatar_url,
        }