"""Synthetic fixtures exercise file formats without distributing source datasets."""

from pathlib import Path

import pytest

from trail_conditions.catalog.schemas import Source
from trail_conditions.ingest.gis import read_gpx, read_vector

SOURCE = Source(
    source="fixture", source_id="survey", source_url="https://example.com", license="synthetic fixture",
    retrieved_at="2026-01-01T00:00:00Z",
)


@pytest.mark.parametrize("suffix", [".geojson", ".shp", ".gpkg"])
def test_gis_files_normalize_crs_and_stable_usfs_fields(tmp_path: Path, suffix: str) -> None:
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import LineString

    path = tmp_path / ("trails" + suffix)
    trail = LineString([(-122.0, 47.5), (-122.01, 47.51)])
    frame = gpd.GeoDataFrame({"TRAIL_CN": ["955"], "TRAIL_NAME": ["Synthetic Path"]},
                             geometry=[trail], crs="EPSG:4326").to_crs("EPSG:3857")
    frame.to_file(path, index=False)
    candidate, = read_vector(path, SOURCE, adapter="usfs")
    assert candidate["properties"]["name"] == "Synthetic Path"
    assert candidate["properties"]["provenance"]["source_id"] == "survey:955"
    assert candidate["geometry"]["coordinates"][0] == pytest.approx((-122.0, 47.5))


def test_usgs_adapter_keeps_only_summits(tmp_path: Path) -> None:
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import Point

    path = tmp_path / "places.gpkg"
    gpd.GeoDataFrame(
        {"feature_id": ["1", "2"], "feature_name": ["Summit", "Creek"],
         "feature_class": ["Summit", "Stream"], "elev_in_m": [900, 500]},
        geometry=[Point(-122, 47), Point(-121, 46)], crs="EPSG:4326",
    ).to_file(path, index=False)
    candidate, = read_vector(path, SOURCE, adapter="usgs")
    assert candidate["properties"]["kind"] == "peak"
    assert candidate["properties"]["elevation_m"] == 900


def test_gpx_preserves_disconnected_segments(tmp_path: Path) -> None:
    pytest.importorskip("defusedxml")
    path = tmp_path / "track.gpx"
    path.write_text(
        '<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Test</name>'
        '<trkseg><trkpt lat="47" lon="-122"/><trkpt lat="47.01" lon="-122"/></trkseg>'
        '<trkseg><trkpt lat="47.02" lon="-123"/><trkpt lat="47.03" lon="-123"/></trkseg>'
        '</trk></gpx>', encoding="utf-8",
    )
    candidate, = read_gpx(path, SOURCE)
    assert candidate["geometry"]["type"] == "MultiLineString"
    assert candidate["geometry"]["coordinates"][0][0] == (-122, 47)
    assert candidate["properties"]["provenance"]["source_id"] == "survey:trk:1"
