"""HTTP endpoints for account registration and access."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from trail_conditions.accounts.models import User
from trail_conditions.accounts.passwords import dummy_hash, hasher, verify_password
from trail_conditions.accounts.schemas import LoginInput, Message, RegistrationInput
from trail_conditions.accounts.sessions import (
    create_session,
    request_session_digest,
    revoke_session,
    set_session_cookie,
)
from trail_conditions.config import Settings, get_settings
from trail_conditions.database import get_session


class AccountRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                response = await handler(request)
            except RequestValidationError:
                response = JSONResponse({"detail": "Invalid account input"}, status_code=422)
            response.headers["Cache-Control"] = "no-store"
            return response

        return handle


router = APIRouter(prefix="/auth", tags=["accounts"], route_class=AccountRoute)
AccountDB = Annotated[Session, Depends(get_session)]
AccountSettings = Annotated[Settings, Depends(get_settings)]


@router.post("/register", status_code=202, response_model=Message)
def register(payload: RegistrationInput, db: AccountDB) -> Message:
    user = User(email=payload.email, password_hash=hasher.hash(payload.password.get_secret_value()))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        sqlite_duplicate = str(error.orig) == "UNIQUE constraint failed: users.email"
        if constraint != "uq_users_email" and not sqlite_duplicate:
            raise
    return Message(detail="Registration request accepted")


@router.post("/login", status_code=204)
def login(
    payload: LoginInput, request: Request, response: Response, db: AccountDB,
    settings: AccountSettings,
) -> None:
    candidate = db.execute(select(User.id, User.password_hash).where(User.email == payload.email)).one_or_none()
    db.rollback()
    password = payload.password.get_secret_value()
    matches = verify_password(candidate.password_hash if candidate else dummy_hash, password)
    if candidate is None or not matches:
        raise HTTPException(401, "Invalid email or password")

    password_hash = candidate.password_hash
    replacement = hasher.hash(password) if hasher.check_needs_rehash(password_hash) else None
    # Serialize session creation with password resets and verify that the hash is still current.
    user = db.scalar(select(User).where(User.id == candidate.id).with_for_update())
    if user is None or user.password_hash != password_hash:
        raise HTTPException(401, "Invalid email or password")
    if replacement is not None:
        user.password_hash = replacement
    revoke_session(db, request_session_digest(request, settings))
    token = create_session(db, user.id, settings)
    db.commit()
    set_session_cookie(response, token, settings)
