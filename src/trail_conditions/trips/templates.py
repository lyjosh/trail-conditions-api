"""Editable defaults for the optional essentials checklist."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from trail_conditions.trips.models import Category

ItemLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Quantity = Annotated[int, Field(ge=1, le=999)]


class TemplateItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: ItemLabel
    category: Category
    quantity: Quantity = 1


def default_essentials() -> list[TemplateItem]:
    return [
        TemplateItem(label="Offline map and compass", category="navigation"),
        TemplateItem(label="Headlamp and spare batteries", category="essentials"),
        TemplateItem(label="Sun protection", category="essentials"),
        TemplateItem(label="First aid kit", category="emergency"),
        TemplateItem(label="Emergency shelter", category="emergency"),
        TemplateItem(label="Fire starter", category="emergency"),
        TemplateItem(label="Repair kit", category="essentials"),
        TemplateItem(label="Extra food", category="food_water"),
        TemplateItem(label="Water and a treatment method", category="food_water"),
        TemplateItem(label="Extra layers", category="clothing"),
    ]
