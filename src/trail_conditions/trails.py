"""Trail catalog routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from trail_conditions.database import get_session
from trail_conditions.models import Trail
from trail_conditions.schemas import TrailRead

router = APIRouter(prefix="/trails", tags=["trails"])


@router.get("", response_model=list[TrailRead])
def list_trails(
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Trail]:
    statement = select(Trail).order_by(Trail.slug).limit(limit).offset(offset)
    return list(session.scalars(statement))
