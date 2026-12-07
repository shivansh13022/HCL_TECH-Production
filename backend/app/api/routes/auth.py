from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.dependencies import get_current_user
from app.auth.security import create_access_token, hash_password, verify_password
from app.auth.store import UserRecord, user_store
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
