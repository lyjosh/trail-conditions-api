"""Trail catalog routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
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


@router.get("/{slug}", response_model=TrailRead, responses={404: {"description": "Trail not found"}})
def get_trail(slug: str, session: Annotated[Session, Depends(get_session)]) -> TrailRead:
    # Release the database connection before weather endpoints make network requests.
    with session.begin():
        trail = session.get(Trail, slug)
        if trail is None:
            raise HTTPException(status_code=404, detail="Trail not found")
        return TrailRead.model_validate(trail)
