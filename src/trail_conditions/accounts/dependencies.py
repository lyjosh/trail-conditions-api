"""Reusable identity dependency for owner-scoped API endpoints."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from trail_conditions.accounts.models import User, UserSession
from trail_conditions.accounts.security import enforce_csrf
from trail_conditions.accounts.sessions import request_session_digest
from trail_conditions.config import Settings, get_settings
from trail_conditions.database import get_session

AccountDB = Annotated[Session, Depends(get_session)]
AccountSettings = Annotated[Settings, Depends(get_settings)]


def require_user(request: Request, db: AccountDB, settings: AccountSettings) -> User:
    enforce_csrf(request, settings)
    digest = request_session_digest(request, settings)
    if digest is not None:
        user = db.scalar(
            select(User).join(UserSession, UserSession.user_id == User.id)
            .where(UserSession.token_digest == digest, UserSession.expires_at > datetime.now(UTC))
        )
        if user is not None:
            return user
    raise HTTPException(401, "Authentication required")


CurrentUser = Annotated[User, Depends(require_user)]
