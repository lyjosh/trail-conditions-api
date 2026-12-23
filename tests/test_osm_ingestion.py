"""Read a generated PBF with synthetic geometry and source IDs."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from trail_conditions.ingest.osm import read_osm


def test_pbf_extract_separates_hike_relations_paths_and_named_points(tmp_path: Path) -> None:
    osmium = pytest.importorskip("osmium")
    xml = tmp_path / "washington.osm"
    xml.write_text(
        '<osm version="0.6">'
        '<node id="1" lat="47" lon="-122"><tag k="highway" v="trailhead"/></node>'
        '<node id="2" lat="47.01" lon="-122"><tag k="natural" v="peak"/><tag k="ele" v="550"/></node>'
        '<node id="3" lat="47.02" lon="-122"><tag k="tourism" v="viewpoint"/></node>'
        '<way id="10"><nd ref="1"/><nd ref="2"/><tag k="highway" v="footway"/></way>'
        '<way id="11"><nd ref="2"/><nd ref="3"/><tag k="highway" v="path"/></way>'
        '<relation id="20"><member type="way" ref="10" role=""/><member type="way" ref="11" role="forward"/>'
        '<tag k="type" v="route"/><tag k="route" v="hiking"/><tag k="name" v="Example Hike"/></relation>'
        '<relation id="21"><member type="way" ref="12" role=""/>'
        '<tag k="type" v="route"/><tag k="route" v="foot"/></relation></osm>',
        encoding="utf-8",
    )
    path = tmp_path / "washington.osm.pbf"
    with osmium.SimpleWriter(path) as writer:
        for element in osmium.FileProcessor(xml):
            writer.add(element)

    records = list(read_osm(path, datetime(2026, 1, 1, tzinfo=UTC)))
    by_id = {row["properties"]["provenance"]["source_id"]: row for row in records}
    assert by_id["node/1"]["properties"]["kind"] == "trailhead"
    assert by_id["node/2"]["properties"]["elevation_m"] == 550
    assert by_id["node/3"]["properties"]["kind"] == "viewpoint"
    assert by_id["way/11"]["properties"]["kind"] == "segment"
    hike = by_id["relation/20"]
    assert hike["properties"]["complete_members"]
    assert hike["properties"]["members"][1]["role"] == "forward"
    assert hike["properties"]["provenance"]["license"] == "ODbL-1.0"
    assert hike["geometry"]["coordinates"][1][0] == (-122, 47.01)
    assert by_id["relation/21"]["geometry"] is None
    assert not by_id["relation/21"]["properties"]["complete_members"]
