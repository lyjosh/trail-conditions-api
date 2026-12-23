from trail_conditions.seed import load_spatial_starter, load_trails


def test_bundled_trails_have_unique_slugs_and_washington_locations() -> None:
    trails = load_trails()
    assert len(trails) >= 3
    assert len({trail.slug for trail in trails}) == len(trails)
    for trail in trails:
        assert 45.5 <= trail.latitude <= 49.1
        assert -125 <= trail.longitude <= -116.9


def test_spatial_starter_supplements_existing_trails_with_reviewed_routes_and_peaks() -> None:
    data = load_spatial_starter()
    trails = {trail.slug: trail for trail in load_trails() + data.trails}
    assert set(trails) == {"hurricane-hill", "rattlesnake-ledge", "skyline-trail-loop", "nisqually-vista"}
    routes = {route.trail_slug: route for route in data.routes}
    assert set(routes) == set(trails) - {"skyline-trail-loop"}
    assert all(route.provenance.source == "Washington RCO Trails Database" for route in data.routes)
    for route in data.routes:
        assert all(-125 <= lon <= -116 and 45.5 <= lat <= 49.1 for lon, lat in route.coordinates)
    assert {profile.trail_slug for profile in data.profiles} == set(routes)
    for profile in data.profiles:
        distance_km = profile.samples[-1].distance_m / 1000
        assert abs(distance_km - trails[profile.trail_slug].distance_km) < 1
        assert profile.provenance.source == "USGS 3DEP"
    assert len(data.peaks) == 8
    assert all(peak.provenance.source_id.isdecimal() for peak in data.peaks)
