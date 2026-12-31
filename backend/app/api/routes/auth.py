"""Thin authentication route handlers delegating business logic to auth_service."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    SignupRequest,
    UserResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """Register a new user account."""
    return auth_service.register_user(db, payload)


@router.post("/login", response_model=AuthResponse, status_code=status.HTTP_200_OK)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """Authenticate by username or email and password."""
    return auth_service.authenticate_user(db, payload)


@router.post("/refresh", response_model=AuthResponse, status_code=status.HTTP_200_OK)
def refresh_tokens(payload: RefreshRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """Rotate refresh token and return a new token pair."""
    return auth_service.refresh_user_session(db, payload.refresh_token)


@router.post("/logout", response_model=MessageResponse, status_code=status.HTTP_200_OK)
def logout(
    payload: LogoutRequest | None = None,
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke the active refresh token and confirm logout."""
    token = payload.refresh_token if payload else None
    auth_service.logout_user(db, token)
    return MessageResponse(message="Logged out successfully.")


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile."""
    return UserResponse.model_validate(current_user)
