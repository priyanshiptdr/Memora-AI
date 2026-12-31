"""Authentication service layer."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, ConflictError
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import AuthResponse, LoginRequest, SignupRequest, UserResponse

logger = get_logger("auth_service")


def _issue_session_tokens(
    db: Session,
    user: User,
    *,
    remember_me: bool = False,
) -> AuthResponse:
    access_token, expires_in = create_access_token(user.id, user.username)
    refresh_token, _jti, expires_at = create_refresh_token(user.id, remember_me=remember_me)

    db_token = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(refresh_token),
        expires_at=expires_at,
    )
    db.add(db_token)
    db.commit()
    db.refresh(user)

    return AuthResponse(
        user=UserResponse.model_validate(user),
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=expires_in,
    )


def register_user(db: Session, payload: SignupRequest) -> AuthResponse:
    """Create a new user account with hashed password and issue initial tokens."""
    existing_username = db.scalar(
        select(User).where(func.lower(User.username) == payload.username.lower())
    )
    if existing_username is not None:
        raise ConflictError("Username is already taken.", field="username")

    existing_email = db.scalar(
        select(User).where(func.lower(User.email) == payload.email.lower())
    )
    if existing_email is not None:
        raise ConflictError("An account with this email already exists.", field="email")

    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    db.add(user)

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Username or email is already registered.") from exc

    logger.info("Registered new user id=%s", user.id)
    return _issue_session_tokens(db, user, remember_me=False)


def authenticate_user(db: Session, payload: LoginRequest) -> AuthResponse:
    """Authenticate a user by username or email and return a fresh token pair."""
    normalized = payload.identifier.lower()
    user = db.scalar(
        select(User).where(
            or_(
                func.lower(User.email) == normalized,
                func.lower(User.username) == normalized,
            )
        )
    )

    if user is None or not verify_password(payload.password, user.password_hash):
        logger.warning("Failed login attempt for identifier=%s", normalized)
        raise AuthenticationError("Invalid username/email or password.")

    logger.info("User logged in id=%s", user.id)
    return _issue_session_tokens(db, user, remember_me=payload.remember_me)


def refresh_user_session(db: Session, refresh_token: str) -> AuthResponse:
    """Validate and rotate a refresh token, issuing a new token pair."""
    payload = decode_token(refresh_token, expected_type="refresh")
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise AuthenticationError("Invalid token subject.") from exc

    token_digest = hash_token(refresh_token)
    now = datetime.now(timezone.utc)

    stored_token = db.scalar(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.token_hash == token_digest,
        )
    )
    if stored_token is None:
        raise AuthenticationError("Refresh session is invalid or has been revoked.")

    if stored_token.revoked_at is not None:
        # Possible token reuse: revoke all active sessions for this user
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        db.commit()
        logger.warning("Detected revoked refresh token reuse for user id=%s", user_id)
        raise AuthenticationError("Refresh session has been revoked. Please sign in again.")

    expires_at = (
        stored_token.expires_at
        if stored_token.expires_at.tzinfo is not None
        else stored_token.expires_at.replace(tzinfo=timezone.utc)
    )
    if expires_at <= now:
        stored_token.revoked_at = now
        db.commit()
        raise AuthenticationError("Refresh session has expired. Please sign in again.")

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise AuthenticationError("Account no longer exists.")

    stored_token.revoked_at = now
    remember_me = bool(payload.get("remember_me", False))
    return _issue_session_tokens(db, user, remember_me=remember_me)


def logout_user(db: Session, refresh_token: str | None) -> None:
    """Revoke the provided refresh token if valid."""
    if not refresh_token:
        return

    try:
        payload = decode_token(refresh_token, expected_type="refresh")
        user_id = uuid.UUID(str(payload["sub"]))
    except (AuthenticationError, ValueError):
        return

    now = datetime.now(timezone.utc)
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.token_hash == hash_token(refresh_token),
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    db.commit()
    logger.info("Revoked refresh token for user id=%s", user_id)


def get_user_by_id(db: Session, user_id: uuid.UUID) -> User:
    """Fetch an existing user by ID or raise AuthenticationError."""
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise AuthenticationError("Authenticated user not found.")
    return user
