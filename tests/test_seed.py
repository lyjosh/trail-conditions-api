from trail_conditions.seed import load_popular_trails, load_spatial_starter, load_trails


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


def test_popular_trail_expansion_has_complete_routes_and_profiles() -> None:
    agency, osm = load_popular_trails()
    starter = {trail.slug for trail in load_trails() + load_spatial_starter().trails}
    trails = {trail.slug: trail for trail in agency.trails + osm.trails}
    routes = {route.trail_slug: route for route in agency.routes + osm.routes}
    profiles = {profile.trail_slug: profile for profile in agency.profiles + osm.profiles}
    assert len(agency.trails) + len(osm.trails) == len(trails) == 150
    assert set(trails) == set(routes) == set(profiles)
    assert not starter.intersection(trails)
    assert all(route.provenance.license == "ODbL-1.0" for route in osm.routes)
    assert all(route.provenance.source != "OpenStreetMap" for route in agency.routes)
    for slug, trail in trails.items():
        assert (trail.longitude, trail.latitude) == routes[slug].coordinates[0]
        assert abs(profiles[slug].samples[-1].distance_m - trail.distance_km * 1000) <= 0.51
        assert round(profiles[slug].statistics()["gain_m"]) == trail.elevation_gain_m
