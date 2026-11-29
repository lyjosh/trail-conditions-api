import pytest
from pydantic import ValidationError

from trail_conditions.models import Trail
from trail_conditions.schemas import TrailRead


def test_trail_schema_serializes_orm_attributes() -> None:
    trail = Trail(
        slug="example-trail",
        name="Example Trail",
        region="Washington",
        latitude=47.0,
        longitude=-121.0,
        distance_km=6.4,
        elevation_gain_m=350,
        source_url="https://example.org/trails/example",
    )

    result = TrailRead.model_validate(trail)

    assert result.slug == "example-trail"
    assert result.trailhead_elevation_m is None
    assert result.high_point_elevation_m is None
    assert result.model_dump(mode="json")["source_url"] == trail.source_url

    trail.latitude = 91
    with pytest.raises(ValidationError, match="latitude"):
        TrailRead.model_validate(trail)
