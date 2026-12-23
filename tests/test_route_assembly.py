import pytest

from trail_conditions.ingest.assembly import assemble_route

A = (-122.0, 47.0)
B = (-122.0, 47.01)
C = (-122.01, 47.01)
D = (-122.01, 47.0)


@pytest.fixture(autouse=True)
def require_geometry_tools() -> None:
    pytest.importorskip("pyproj")
    pytest.importorskip("shapely")


def test_route_assembles_orients_and_calculates_distance() -> None:
    loop = assemble_route([[B, A], [D, A], [B, C], [D, C]], A, "loop")
    assert loop.coordinates == [A, B, C, D, A]
    assert loop.distance_m == pytest.approx(3748, abs=5)
    assert loop.largest_join_m == 0

    out = assemble_route([[A, B], [C, B]], A, "out_and_back")
    direct = assemble_route([[A, B], [C, B]], A, "point_to_point")
    assert out.coordinates == [A, B, C, B, A]
    assert out.distance_m == pytest.approx(2 * direct.distance_m)


@pytest.mark.parametrize("segments,route_type,message", [
    ([[A, B], [C, D]], "point_to_point", "disconnected"),
    ([[A, B], [B, C], [B, D]], "point_to_point", "branches"),
    ([[A, B], [B, A]], "out_and_back", "overlapping"),
    ([[A, B], [B, C]], "loop", "does not close"),
])
def test_assembly_rejects_bad_candidates(segments: list, route_type: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        assemble_route(segments, A, route_type)


def test_small_join_records_the_gap_and_reuses_source_endpoint() -> None:
    almost_b = (B[0] + 0.00002, B[1])
    route = assemble_route([[A, B], [almost_b, C]], A, "point_to_point")
    assert route.coordinates == [A, B, C]
    assert 0 < route.largest_join_m < 2
