import pytest

from trail_conditions.condition_rules import TemperatureBand, analyze_temperature


@pytest.mark.parametrize(
    "celsius,band",
    [(None, "unknown"), (float("nan"), "unknown"), (-1, "freezing"),
     (0, "freezing"), (2, "near_freezing"), (2.1, "above_freezing")],
)
def test_temperature_bands(celsius: float | None, band: TemperatureBand) -> None:
    signal = analyze_temperature(celsius)

    assert signal.band == band
    assert signal.celsius == (None if band == "unknown" else celsius)
