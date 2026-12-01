import pytest

from trail_conditions.planning import estimate_hike_minutes


@pytest.mark.parametrize("distance,ascent,pace,minutes", [
    (8, 600, 4, 180),
    (8, 0, 2, 240),
    (1.01, 0, 4, 16),
])
def test_hike_duration_uses_distance_ascent_and_pace(
    distance: float, ascent: int, pace: float, minutes: int
) -> None:
    assert estimate_hike_minutes(distance, ascent, pace) == minutes


def test_hike_duration_rejects_nonpositive_pace() -> None:
    with pytest.raises(ValueError, match="Pace"):
        estimate_hike_minutes(3, 100, 0)
