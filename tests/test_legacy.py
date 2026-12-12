"""Reading the cover settings left behind by kesteraernoudt/dobiss."""

from __future__ import annotations

import pytest
from legacy import (
    LEGACY_TRAVEL_DOWN,
    LEGACY_TRAVEL_UP,
    LEGACY_USE_TIMED,
    legacy_travel_times,
    uses_timed_covers,
)


def test_timed_mode_is_recognised() -> None:
    """Only an explicit true counts as timed mode."""
    assert uses_timed_covers({LEGACY_USE_TIMED: True})
    assert not uses_timed_covers({LEGACY_USE_TIMED: False})
    assert not uses_timed_covers({})


def test_travel_times_as_the_issue_reports_them() -> None:
    """The attributes from issue #11 come through unchanged."""
    attributes = {LEGACY_TRAVEL_DOWN: 13, LEGACY_TRAVEL_UP: 13}
    assert legacy_travel_times(attributes) == (13.0, 13.0)


def test_up_and_down_are_not_swapped() -> None:
    """The result is (up, down), whatever order the attributes came in."""
    attributes = {LEGACY_TRAVEL_DOWN: 20, LEGACY_TRAVEL_UP: 24.5}
    assert legacy_travel_times(attributes) == (24.5, 20.0)


def test_a_missing_direction_falls_back_like_the_old_integration() -> None:
    """The old integration restored each direction on its own, defaulting to 55."""
    assert legacy_travel_times({LEGACY_TRAVEL_UP: 30}) == (30.0, 55.0)
    assert legacy_travel_times({LEGACY_TRAVEL_DOWN: 30}) == (55.0, 30.0)


@pytest.mark.parametrize(
    "attributes",
    [
        {},
        {"current_position": 40, "last_direction_up": True},
        {LEGACY_TRAVEL_UP: 55, LEGACY_TRAVEL_DOWN: 55},
        {LEGACY_TRAVEL_UP: "55", LEGACY_TRAVEL_DOWN: 55.0},
    ],
)
def test_nothing_to_take_over(attributes: dict) -> None:
    """No times, or only the default, leaves the cover on the global times."""
    assert legacy_travel_times(attributes) is None


def test_numbers_typed_as_text_are_accepted() -> None:
    """The developer tools let people write the attributes as text."""
    attributes = {LEGACY_TRAVEL_UP: " 18 ", LEGACY_TRAVEL_DOWN: "16.5"}
    assert legacy_travel_times(attributes) == (18.0, 16.5)


@pytest.mark.parametrize(
    "bad", [0, -5, 601, "fast", None, True, "nan", "inf", [13], {"s": 13}]
)
def test_unusable_values_are_ignored(bad: object) -> None:
    """A value the position estimate cannot use is treated as not set."""
    assert legacy_travel_times({LEGACY_TRAVEL_UP: bad, LEGACY_TRAVEL_DOWN: 20}) == (
        55.0,
        20.0,
    )
    assert legacy_travel_times({LEGACY_TRAVEL_UP: bad}) is None
