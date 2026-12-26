"""Persist custom equipment and add missing template items on request."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from trail_conditions.accounts.dependencies import AccountDB, AccountSettings, CurrentUser
from trail_conditions.trips.models import Category, ChecklistItem
from trail_conditions.trips.routes import PrivateTripRoute, owned_trip
from trail_conditions.trips.templates import ItemLabel, Quantity, TemplateItem

MAX_ITEMS = 200
router = APIRouter(prefix="/trips/{trip_id}/checklist", tags=["checklist"], route_class=PrivateTripRoute)


class ItemCreate(TemplateItem):
    packed: bool = False


class ItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: ItemLabel = "Equipment"
    category: Category = "personal"
    quantity: Quantity = 1
    packed: bool = False


class ItemRead(ItemCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class ChecklistRead(BaseModel):
    items: list[ItemRead]
    total: int
    packed: int


def items_for(db: Session, trip_id: UUID) -> list[ChecklistItem]:
    return list(db.scalars(
        select(ChecklistItem).where(ChecklistItem.trip_id == trip_id)
        .order_by(ChecklistItem.category, ChecklistItem.label, ChecklistItem.id)
    ))


def checklist(items: list[ChecklistItem]) -> ChecklistRead:
    return ChecklistRead(items=[ItemRead.model_validate(item) for item in items], total=len(items),
                         packed=sum(item.packed for item in items))


def require_item(db: Session, trip_id: UUID, item_id: UUID) -> ChecklistItem:
    item = db.scalar(select(ChecklistItem).where(ChecklistItem.trip_id == trip_id, ChecklistItem.id == item_id))
    if item is None:
        raise HTTPException(404, "Equipment item not found")
    return item


@router.get("")
def get_checklist(trip_id: UUID, db: AccountDB, user: CurrentUser) -> ChecklistRead:
    owned_trip(db, user.id, trip_id)
    return checklist(items_for(db, trip_id))


@router.post("", status_code=201)
def add_item(trip_id: UUID, payload: ItemCreate, db: AccountDB, user: CurrentUser) -> ItemRead:
    owned_trip(db, user.id, trip_id, lock=True)
    if len(items_for(db, trip_id)) >= MAX_ITEMS:
        raise HTTPException(409, "This checklist is full")
    item = ChecklistItem(trip_id=trip_id, **payload.model_dump())
    db.add(item)
    db.flush()
    result = ItemRead.model_validate(item)
    db.commit()
    return result


@router.patch("/{item_id}")
def update_item(trip_id: UUID, item_id: UUID, payload: ItemUpdate, db: AccountDB, user: CurrentUser) -> ItemRead:
    owned_trip(db, user.id, trip_id, lock=True)
    item = require_item(db, trip_id, item_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    result = ItemRead.model_validate(item)
    db.commit()
    return result


@router.delete("/{item_id}", status_code=204)
def delete_item(trip_id: UUID, item_id: UUID, db: AccountDB, user: CurrentUser) -> Response:
    owned_trip(db, user.id, trip_id, lock=True)
    db.delete(require_item(db, trip_id, item_id))
    db.commit()
    return Response(status_code=204)


@router.post("/essentials")
def add_essentials(trip_id: UUID, db: AccountDB, user: CurrentUser, settings: AccountSettings) -> ChecklistRead:
    owned_trip(db, user.id, trip_id, lock=True)
    items = items_for(db, trip_id)
    known = {item.label.casefold() for item in items}
    for template in settings.trip_essentials:
        if template.label.casefold() not in known:
            known.add(template.label.casefold())
            items.append(ChecklistItem(trip_id=trip_id, **template.model_dump()))
            db.add(items[-1])
    if len(items) > MAX_ITEMS:
        raise HTTPException(409, "This checklist is full")
    db.flush()
    result = checklist(items_for(db, trip_id))
    db.commit()
    return result
