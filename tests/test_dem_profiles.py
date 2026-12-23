from pathlib import Path

import pytest

from trail_conditions.catalog.schemas import Source
from trail_conditions.ingest.dem import build_profile
from trail_conditions.ingest.schemas import RouteInput

SOURCE = Source(
    source="fixture", source_id="dem", source_url="https://example.com", license="synthetic fixture",
    retrieved_at="2026-01-01T00:00:00Z",
)


def raster_fixture(path: Path, levels: list[float]) -> None:
    numpy = pytest.importorskip("numpy")
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin

    with rasterio.open(
        path, "w", driver="GTiff", height=1, width=5, count=1, dtype="float32", crs="EPSG:4326",
        transform=from_origin(-122.0005, 47.0005, 0.001, 0.001), nodata=-9999,
    ) as output:
        output.write(numpy.array([levels], dtype=numpy.float32), 1)


def route_fixture(end: float = -121.996) -> RouteInput:
    return RouteInput(
        trail_slug="fixture", coordinates=[(-122, 47), (end, 47)], route_type="point_to_point",
        provenance=SOURCE,
    )


def test_profile_reports_smoothed_gain_loss_high_and_low(tmp_path: Path) -> None:
    projection = pytest.importorskip("pyproj")
    raster = tmp_path / "elevation.tif"
    raster_fixture(raster, [100, 110, 160, 140, 120])
    route = route_fixture()
    length = projection.Geod(ellps="WGS84").inv(*route.coordinates[0], *route.coordinates[-1])[2]
    profile = build_profile(route, raster, length / 4, SOURCE)
    assert [sample.elevation_m for sample in profile.samples] == [100, 110, 140, 140, 120]
    assert profile.samples[-1].distance_m == pytest.approx(length, abs=0.001)
    assert profile.statistics() == {
        "min_elevation_m": 100, "max_elevation_m": 140, "gain_m": 40, "loss_m": 20,
    }


def test_dem_refuses_nodata_and_missing_coverage(tmp_path: Path) -> None:
    pytest.importorskip("pyproj")
    raster = tmp_path / "elevation.tif"
    raster_fixture(raster, [100, 110, -9999, 140, 120])
    with pytest.raises(ValueError, match="missing or invalid elevation"):
        build_profile(route_fixture(), raster, 75, SOURCE)
    with pytest.raises(ValueError, match="does not cover"):
        build_profile(route_fixture(end=-121.99), raster, 80, SOURCE)
