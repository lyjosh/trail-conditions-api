"""HTTP endpoints for account registration and access."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from trail_conditions.accounts.models import User
from trail_conditions.accounts.passwords import hasher
from trail_conditions.accounts.schemas import Message, RegistrationInput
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
