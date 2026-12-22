"""Issue and redeem account tokens with database-enforced single use."""

from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from trail_conditions.accounts.email import EmailDeliveryError, send_account_link
from trail_conditions.accounts.models import AccountToken, User
from trail_conditions.accounts.sessions import token_digest
from trail_conditions.config import Settings
from trail_conditions.request_logging import LOGGER

Purpose = Literal["reset_password", "verify_email"]


def issue_account_link(
    factory: sessionmaker[Session], settings: Settings, email: str, purpose: Purpose,
) -> None:
    """Perform lookup and delivery after the generic request response has been sent."""
    reset = purpose == "reset_password"
    token = token_urlsafe(32)
    try:
        with factory.begin() as db:
            user = db.scalar(select(User).where(User.email == email).with_for_update())
            if user is None or (not reset and user.email_verified_at is not None):
                return
            criteria = (AccountToken.user_id == user.id, AccountToken.purpose == purpose)
            now = datetime.now(UTC)
            recent = db.scalar(select(AccountToken.token_digest).where(
                *criteria,
                AccountToken.expires_at > now,
                AccountToken.created_at > now - timedelta(seconds=60),
            ))
            if recent is not None:
                return
            db.execute(delete(AccountToken).where(*criteria))
            ttl = settings.auth_reset_ttl_seconds if reset else settings.auth_verify_ttl_seconds
            db.add(AccountToken(
                token_digest=token_digest(token), user_id=user.id, purpose=purpose,
                created_at=now, expires_at=now + timedelta(seconds=ttl),
            ))
        page = "reset-password" if reset else "verify-email"
        subject = "Reset your Trail Conditions password" if reset else "Verify your Trail Conditions email"
        send_account_link(settings, email, subject, f"{settings.auth_web_origin}/{page}#token={token}")
    except (EmailDeliveryError, SQLAlchemyError):
        LOGGER.warning("account.email_delivery_failed", extra={"context": {"purpose": purpose}})


def consume_token(db: Session, token: str, purpose: Purpose, owner_id: UUID | None = None) -> User:
    digest = token_digest(token)
    criteria = (AccountToken.token_digest == digest, AccountToken.purpose == purpose)
    user_id = db.scalar(select(AccountToken.user_id).where(
        *criteria, AccountToken.expires_at > datetime.now(UTC),
    ))
    if user_id is None or (owner_id is not None and user_id != owner_id):
        raise HTTPException(400, "Account link is invalid or expired")

    # Acquire locks in the same order as token issuance and login.
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    used = db.scalar(delete(AccountToken).where(
        *criteria, AccountToken.expires_at > datetime.now(UTC),
    ).returning(AccountToken.user_id))
    if user is None or used is None:
        raise HTTPException(400, "Account link is invalid or expired")
    return user
