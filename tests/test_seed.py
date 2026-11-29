from trail_conditions.seed import load_trails


def test_bundled_trails_have_unique_slugs_and_washington_locations() -> None:
    trails = load_trails()
    assert len(trails) >= 3
    assert len({trail.slug for trail in trails}) == len(trails)
    for trail in trails:
        assert 45.5 <= trail.latitude <= 49.1
        assert -125 <= trail.longitude <= -116.9
