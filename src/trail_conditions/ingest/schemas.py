"""Canonical on-disk format for reviewed geographic imports."""

from itertools import pairwise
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


    @model_validator(mode="after")
    def verify_route_shape(self) -> "RouteInput":
        path = self.coordinates
        if self.route_type == "point_to_point":
            if path[0] == path[-1]:
                raise ValueError("A point-to-point route needs distinct start and finish points")
        elif path[0] != path[-1]:
            raise ValueError("A loop or out-and-back must return to its start")
        if self.route_type == "loop" and len(set(path)) < 3:
            raise ValueError("A loop requires at least three distinct vertices")
        if self.route_type == "out_and_back" and (len(path) % 2 == 0 or path != path[::-1]):
            raise ValueError("An out-and-back must include the outbound line in reverse")
        return self


class PeakInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    kind: PeakKind = "peak"
    coordinates: Position
    elevation_m: Annotated[float | None, Field(allow_inf_nan=False)] = None
    provenance: Source


class ElevationSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    distance_m: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    elevation_m: Annotated[float, Field(ge=-1000, le=9000, allow_inf_nan=False)]


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trail_slug: Slug
    samples: Annotated[list[ElevationSample], Field(min_length=2, max_length=5001)]
    spacing_m: Annotated[float, Field(ge=5, le=1000)]
    method: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    provenance: Source

    @field_validator("samples")
    @classmethod
    def ordered_distances(cls, samples: list[ElevationSample]) -> list[ElevationSample]:
        if samples[0].distance_m != 0 or any(
            first.distance_m >= second.distance_m for first, second in pairwise(samples)
        ):
            raise ValueError("Profile distances must start at zero and increase")
        return samples

    def statistics(self) -> dict[str, float]:
        levels = [sample.elevation_m for sample in self.samples]
        changes = [end - start for start, end in pairwise(levels)]
        return {
            "gain_m": round(sum(value for value in changes if value > 0), 2),
            "loss_m": round(-sum(value for value in changes if value < 0), 2),
            "min_elevation_m": min(levels),
            "max_elevation_m": max(levels),
        }


class ImportDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trails: list[TrailRead] = Field(default_factory=list, max_length=10000)
    routes: list[RouteInput] = Field(default_factory=list, max_length=10000)
    profiles: list[ProfileInput] = Field(default_factory=list, max_length=10000)
    peaks: list[PeakInput] = Field(default_factory=list, max_length=10000)

    @model_validator(mode="after")
    def verify_unique_entries(self) -> "ImportDataset":
        keys = (
            ("trail slugs", [trail.slug for trail in self.trails]),
            ("route slugs", [route.trail_slug for route in self.routes]),
            ("profile slugs", [profile.trail_slug for profile in self.profiles]),
            ("peak slugs", [peak.slug for peak in self.peaks]),
            ("route source IDs", [(r.provenance.source, r.provenance.source_id) for r in self.routes]),
            ("peak source IDs", [(p.provenance.source, p.provenance.source_id) for p in self.peaks]),
        )
        for name, values in keys:
            if len(values) != len(set(values)):
                raise ValueError(f"Duplicate {name} in import")
        if {profile.trail_slug for profile in self.profiles} - {route.trail_slug for route in self.routes}:
            raise ValueError("A profile requires its reviewed route in the same import")

        return self
