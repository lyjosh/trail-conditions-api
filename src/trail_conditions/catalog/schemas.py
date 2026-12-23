"""Shared geospatial data contracts."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, StringConstraints

Slug = Annotated[str, Field(max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Position = tuple[Longitude, Latitude]
RouteType = Literal["loop", "out_and_back", "point_to_point"]
Difficulty = Literal["easy", "moderate", "hard"]
PeakKind = Literal["peak", "viewpoint"]


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    source: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    source_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    source_url: Annotated[HttpUrl, Field(max_length=500)]
    license: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    retrieved_at: AwareDatetime


class ElevationSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    distance_m: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    elevation_m: Annotated[float, Field(ge=-1000, le=9000, allow_inf_nan=False)]
