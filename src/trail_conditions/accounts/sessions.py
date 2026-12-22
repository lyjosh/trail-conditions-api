"""Create, revoke, and transport opaque server-side session credentials."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

from fastapi import Request, Response
from sqlalchemy import delete
from sqlalchemy.orm import Session

from trail_conditions.accounts.models import UserSession
from trail_conditions.config import Settings


def token_digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def cookie_name(settings: Settings) -> str:
    return "__Host-trail_session" if settings.environment == "production" else "trail_session"


def request_session_digest(request: Request, settings: Settings) -> str | None:
    token = request.cookies.get(cookie_name(settings))
    return token_digest(token) if token and len(token) == 43 else None


def revoke_session(db: Session, digest: str | None) -> None:
    if digest is not None:
        db.execute(delete(UserSession).where(UserSession.token_digest == digest))


def create_session(db: Session, user_id: UUID, settings: Settings) -> str:
    now = datetime.now(UTC)
    token = token_urlsafe(32)
    db.add(UserSession(
        token_digest=token_digest(token),
        user_id=user_id,
        created_at=now,
        expires_at=now + timedelta(seconds=settings.auth_session_ttl_seconds),
    ))
    return token


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        cookie_name(settings),
        token,
        max_age=settings.auth_session_ttl_seconds,
        secure=settings.environment == "production",
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        cookie_name(settings),
        secure=settings.environment == "production",
        httponly=True,
        samesite="lax",
        path="/",
    )
