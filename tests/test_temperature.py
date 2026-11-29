import pytest

from trail_conditions.temperature import adjust_temperature_c


@pytest.mark.parametrize(
    "temperature,reference,target,expected",
    [
        (10, 400, 1400, 3.5),
        (10, 1400, 400, 16.5),
        (0, 0, 0, 0),
        (None, 400, 1400, None),
        (10, None, 1400, None),
        (10, 400, None, None),
    ],
)
def test_adjust_temperature(
    temperature: float | None, reference: float | None, target: float | None, expected: float | None
) -> None:
    assert adjust_temperature_c(temperature, reference, target) == expected
