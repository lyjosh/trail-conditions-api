"""Public trail representations and validation for catalog imports."""

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class TrailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=160)
    region: str = Field(min_length=1, max_length=120)
    latitude: float = Field(ge=-90, le=90, description="Trailhead latitude in WGS 84.")
    longitude: float = Field(ge=-180, le=180, description="Trailhead longitude in WGS 84.")
    distance_km: float = Field(gt=0, allow_inf_nan=False, description="Total route length.")
    elevation_gain_m: int = Field(ge=0)
    trailhead_elevation_m: int | None = None
    high_point_elevation_m: int | None = None
    source_url: HttpUrl = Field(max_length=500)


class NearbyTrailRead(TrailRead):
    trailhead_distance_km: float = Field(ge=0, description="Geodesic distance to the trailhead.")
