"""HTTP endpoints for account registration and access."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from starlette.responses import JSONResponse

from trail_conditions.accounts.dependencies import AccountDB, AccountSettings, CurrentUser
from trail_conditions.accounts.models import User, UserSession
from trail_conditions.accounts.passwords import dummy_hash, hasher, verify_password
from trail_conditions.accounts.recovery import consume_token, issue_account_link
from trail_conditions.accounts.schemas import (
    AccountRead, AccountUpdate, EmailInput, LoginInput, Message, PasswordResetInput,
    RegistrationInput, TokenInput,
)
from trail_conditions.accounts.security import SAFE_METHODS, enforce_auth_limit, enforce_csrf
from trail_conditions.accounts.sessions import (
    clear_session_cookie,
    create_session,
    request_session_digest,
    revoke_session,
    set_session_cookie,
)


class AccountRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                settings = request.app.state.settings
                enforce_csrf(request, settings)
                if request.method not in SAFE_METHODS:
                    host = request.client.host if request.client else "unknown"
                    await enforce_auth_limit(request, settings, f"ip:{host}")
                response = await handler(request)
            except HTTPException as error:
                response = JSONResponse(
                    {"detail": error.detail}, status_code=error.status_code, headers=error.headers,
                )
            except RequestValidationError:
                response = JSONResponse({"detail": "Invalid account input"}, status_code=422)
            response.headers["Cache-Control"] = "no-store"
            return response

        return handle


router = APIRouter(
    prefix="/auth",
    tags=["accounts"],
    route_class=AccountRoute,
    responses={422: {"model": Message, "description": "Invalid account input"}},
)


async def limit_login(payload: LoginInput, request: Request) -> LoginInput:
    await enforce_auth_limit(request, request.app.state.settings, f"login:{payload.email}")
    return payload


@router.post("/register", status_code=202, response_model=Message)
def register(
    payload: RegistrationInput, db: AccountDB, settings: AccountSettings, background: BackgroundTasks,
) -> Message:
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
    else:
        if settings.auth_email_mode != "disabled":
            background.add_task(
                issue_account_link, sessionmaker(bind=db.get_bind()), settings, payload.email, "verify_email",
            )
    return Message(detail="Registration request accepted")


@router.post("/login", status_code=204)
def login(
    payload: Annotated[LoginInput, Depends(limit_login)], request: Request, response: Response, db: AccountDB,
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


@router.get("/me", response_model=AccountRead)
def read_account(user: CurrentUser) -> AccountRead:
    return AccountRead.model_validate(user)


@router.patch("/me", response_model=AccountRead)
def update_account(payload: AccountUpdate, user: CurrentUser, db: AccountDB) -> AccountRead:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.commit()
    return AccountRead.model_validate(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: AccountDB, settings: AccountSettings) -> None:
    digest = request_session_digest(request, settings)
    if digest is not None:
        revoke_session(db, digest)
        db.commit()
    clear_session_cookie(response, settings)


async def limit_delivery(payload: EmailInput, request: Request) -> EmailInput:
    settings = request.app.state.settings
    if settings.auth_email_mode == "disabled":
        raise HTTPException(503, "Account email delivery is disabled")
    await enforce_auth_limit(request, settings, f"delivery:{payload.email}")
    return payload


DeliveryInput = Annotated[EmailInput, Depends(limit_delivery)]


@router.post("/password-reset/request", status_code=202, response_model=Message)
def request_password_reset(
    payload: DeliveryInput, background: BackgroundTasks, db: AccountDB, settings: AccountSettings,
) -> Message:
    background.add_task(
        issue_account_link, sessionmaker(bind=db.get_bind()), settings, payload.email, "reset_password",
    )
    return Message(detail="If this email is eligible, an account link will be sent")


@router.post("/password-reset/confirm", status_code=204)
def reset_password(payload: PasswordResetInput, db: AccountDB) -> None:
    user = consume_token(db, payload.token.get_secret_value(), "reset_password")
    user.password_hash = hasher.hash(payload.password.get_secret_value())
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.commit()


@router.post("/email-verification/request", status_code=202, response_model=Message)
def request_verification(
    payload: DeliveryInput, background: BackgroundTasks, db: AccountDB, settings: AccountSettings,
) -> Message:
    background.add_task(
        issue_account_link, sessionmaker(bind=db.get_bind()), settings, payload.email, "verify_email",
    )
    return Message(detail="If this email is eligible, an account link will be sent")


@router.post("/email-verification/confirm", status_code=204)
def verify_email(payload: TokenInput, user: CurrentUser, db: AccountDB) -> None:
    verified = consume_token(db, payload.token.get_secret_value(), "verify_email", owner_id=user.id)
    verified.email_verified_at = datetime.now(UTC)
    db.commit()
