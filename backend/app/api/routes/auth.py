import re
import secrets
from urllib.parse import parse_qsl, urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from app.auth.dependencies import get_current_user
from app.auth.oauth import (
    PROVIDERS,
    authorization_url,
    create_state,
    provider_credentials,
    resolve_redirect_uri,
    verify_state,
)
from app.auth.security import create_access_token, hash_password, verify_password
from app.auth.store import UserRecord, user_store
from app.core.config import get_settings
from app.schemas.auth import (
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest) -> UserResponse:
    if user_store.get_user(payload.username) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already registered",
        )
    hashed = hash_password(payload.password)
    record = user_store.create_user(payload.username, payload.email, hashed)
    return UserResponse(username=record.username, email=record.email)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLoginRequest) -> TokenResponse:
    user = user_store.get_user(payload.username)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    token, expires_in = create_access_token(subject=user.username)
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.post("/logout")
def logout(auth_ctx: tuple[UserRecord, str] = Depends(get_current_user)) -> dict[str, str]:
    _, jti = auth_ctx
    user_store.revoke_token(jti)
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserResponse)
def get_me(auth_ctx: tuple[UserRecord, str] = Depends(get_current_user)) -> UserResponse:
    user, _ = auth_ctx
    return UserResponse(username=user.username, email=user.email)


def _redirect_with(redirect_uri: str, **params: str) -> RedirectResponse:
    return RedirectResponse(
        url=f"{redirect_uri}?{urlencode(params)}",
        status_code=status.HTTP_302_FOUND,
    )


def _sanitize_username(provider: str, value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]", "_", value).strip("._-")[:50] or "user"
    return f"{provider}_{cleaned}"[:64]


async def _fetch_oauth_identity(
    provider: str,
    code: str,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
) -> tuple[str, str]:
    """Exchange the code and return (username, email) from the provider profile."""
    callback = f"http://localhost:8000/api/auth/oauth/{provider}/callback"
    async with httpx.AsyncClient(timeout=15.0) as client:
        if provider == "github":
            token_response = await client.post(
                "https://github.com/login/oauth/access_token",
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code,
                    "redirect_uri": callback,
                },
                headers={"Accept": "application/json"},
            )
        else:
            token_response = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": callback,
                },
            )
        token_response.raise_for_status()
        try:
            token_payload = token_response.json()
        except ValueError:
            token_payload = dict(parse_qsl(token_response.text))
        access_token = token_payload.get("access_token")
        if not access_token:
            reason = token_payload.get("error_description") or token_payload.get("error")
            raise RuntimeError(f"OAuth token exchange failed: {reason or 'no access_token'}")

        headers = {"Authorization": f"Bearer {access_token}"}
        if provider == "github":
            headers["Accept"] = "application/vnd.github+json"
            profile_response = await client.get("https://api.github.com/user", headers=headers)
            profile_response.raise_for_status()
            profile = profile_response.json()
            email = str(profile.get("email") or "").strip()
            if not email:
                emails_response = await client.get(
                    "https://api.github.com/user/emails", headers=headers
                )
                emails_response.raise_for_status()
                for entry in emails_response.json():
                    if entry.get("primary") and entry.get("verified"):
                        email = str(entry.get("email") or "")
                        break
            raw_name = str(profile.get("login") or "").strip()
        else:
            profile_response = await client.get(
                "https://www.googleapis.com/oauth2/v3/userinfo", headers=headers
            )
            profile_response.raise_for_status()
            profile = profile_response.json()
            email = str(profile.get("email") or "").strip()
            raw_name = email.split("@")[0] if email else str(profile.get("sub") or "")

    if not email:
        raise RuntimeError("OAuth provider returned no email address")
    return _sanitize_username(provider, raw_name), email


@router.get("/oauth/{provider}")
def oauth_start(provider: str, redirect_uri: str | None = None) -> RedirectResponse:
    if provider not in PROVIDERS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported provider")
    try:
        target = resolve_redirect_uri(redirect_uri)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    client_id, client_secret = provider_credentials(provider)
    if not client_id or not client_secret:
        return _redirect_with(target, error="OAuth credentials not configured")

    return RedirectResponse(
        url=authorization_url(provider, client_id, create_state(provider, target)),
        status_code=status.HTTP_302_FOUND,
    )


@router.get("/oauth/{provider}/callback")
async def oauth_callback(provider: str, request: Request) -> RedirectResponse:
    fallback = get_settings().frontend_oauth_callback_url
    target = verify_state(request.query_params.get("state"), provider) or fallback

    if provider not in PROVIDERS:
        return _redirect_with(target, error="Unsupported provider")
    oauth_error = request.query_params.get("error")
    if oauth_error:
        return _redirect_with(target, error=oauth_error)
    if not verify_state(request.query_params.get("state"), provider):
        return _redirect_with(target, error="Invalid or expired OAuth state")

    code = request.query_params.get("code")
    if not code:
        return _redirect_with(target, error="Missing OAuth authorization code")

    client_id, client_secret = provider_credentials(provider)
    if not client_id or not client_secret:
        return _redirect_with(target, error="OAuth credentials not configured")

    try:
        username, email = await _fetch_oauth_identity(
            provider, code, client_id, client_secret, target
        )
        if user_store.get_user(username) is None:
            user_store.create_user(
                username,
                email,
                hash_password(secrets.token_urlsafe(32)),
            )
        token, _ = create_access_token(username)
        return _redirect_with(target, token=token, username=username, email=email)
    except Exception as exc:  # noqa: BLE001 - always return a clean frontend redirect
        return _redirect_with(target, error=str(exc)[:300] or "OAuth failed")
