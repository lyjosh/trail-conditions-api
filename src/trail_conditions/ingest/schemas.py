"""Canonical on-disk format for reviewed geographic imports."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from trail_conditions.catalog.schemas import Difficulty, PeakKind, Position, RouteType, Slug, Source
from trail_conditions.schemas import TrailRead


class RouteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trail_slug: Slug
    coordinates: Annotated[list[Position], Field(min_length=2, max_length=20000)]
    route_type: RouteType
    difficulty: Difficulty | None = None
    provenance: Source

    @field_validator("coordinates")
    @classmethod
    def verify_distinct_vertices(cls, coordinates: list[Position]) -> list[Position]:
        if any(start == end for start, end in zip(coordinates, coordinates[1:])):
            raise ValueError("Consecutive route coordinates must differ")
        return coordinates


class PeakInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    kind: PeakKind = "peak"
    coordinates: Position
    elevation_m: Annotated[float | None, Field(allow_inf_nan=False)] = None
    provenance: Source


class ImportDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trails: list[TrailRead] = Field(default_factory=list, max_length=10000)
    routes: list[RouteInput] = Field(default_factory=list, max_length=10000)
    peaks: list[PeakInput] = Field(default_factory=list, max_length=10000)

    @model_validator(mode="after")
    def verify_unique_entries(self) -> "ImportDataset":
        keys = (
            ("trail slugs", [trail.slug for trail in self.trails]),
            ("route slugs", [route.trail_slug for route in self.routes]),
            ("peak slugs", [peak.slug for peak in self.peaks]),
            ("route source IDs", [(r.provenance.source, r.provenance.source_id) for r in self.routes]),
            ("peak source IDs", [(p.provenance.source, p.provenance.source_id) for p in self.peaks]),
        )
        for name, values in keys:
            if len(values) != len(set(values)):
                raise ValueError(f"Duplicate {name} in import")
        return self
