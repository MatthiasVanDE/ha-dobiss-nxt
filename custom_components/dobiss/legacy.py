"""Cover settings left behind by kesteraernoudt/dobiss, read for the take-over.

The integration this one replaces kept three cover settings that this one
stores differently:

* timed (position) mode, as the option ``use_timed_covers``, where this
  integration uses ``cover_mode``. Timed was the old default: only an option
  that was saved as off gave plain covers, so an installation that never opened
  the options ran timed covers without the key being there;
* "always report the end position", as the option ``send_end_position_cover``,
  which this integration expresses as the shortest close time;
* each cover's travel times, as the state attributes ``travelling_time_up`` and
  ``travelling_time_down``. They were set by writing the cover's state from the
  developer tools, and only survived a restart because the entity restored them
  from its last state. A timed cover always published them, even unchanged.
  This integration keeps them in the options.

Nothing here imports Home Assistant, so it can be tested on its own.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

LEGACY_USE_TIMED = "use_timed_covers"
LEGACY_END_POSITION = "send_end_position_cover"
LEGACY_TRAVEL_UP = "travelling_time_up"
LEGACY_TRAVEL_DOWN = "travelling_time_down"

#: What the old integration fell back to for a time that was never set.
LEGACY_DEFAULT_TRAVEL = 55.0

#: The largest travel time the options form accepts.
MAX_TRAVEL = 600.0

#: Close time standing in for "always report the end position": any run longer
#: than a second counts as having reached the end stop. Zero would switch the
#: deduction off altogether.
END_POSITION_CLOSE_TIME = 1


def uses_timed_covers(options: Mapping[str, Any], *, saw_timed_covers: bool) -> bool:
    """Whether the old integration ran its covers in timed mode.

    It did unless the option was saved as off. When the option is missing, that
    can mean an old installation on the default or one that never ran the old
    integration at all, so the covers' last states decide: only a timed cover
    published travel times.
    """
    value = options.get(LEGACY_USE_TIMED)
    if value is None:
        return saw_timed_covers
    return bool(value)


def reports_end_position(options: Mapping[str, Any]) -> bool:
    """Whether the old integration always reported open or closed after a run."""
    return options.get(LEGACY_END_POSITION) is True


def has_legacy_travel_times(attributes: Mapping[str, Any]) -> bool:
    """Whether a cover's last state came from an old timed cover."""
    return LEGACY_TRAVEL_UP in attributes or LEGACY_TRAVEL_DOWN in attributes


def legacy_travel_times(attributes: Mapping[str, Any]) -> tuple[float, float] | None:
    """Travel times (up, down) a cover had in the old integration.

    Mirrors how the old integration restored them: each direction on its own,
    falling back to 55 seconds when missing. Returns None when neither was set,
    or when both are that default anyway, so an uncalibrated cover keeps
    following the global travel times instead of being pinned to 55 seconds.
    """
    up = _seconds(attributes.get(LEGACY_TRAVEL_UP))
    down = _seconds(attributes.get(LEGACY_TRAVEL_DOWN))
    if up is None and down is None:
        return None
    times = (
        LEGACY_DEFAULT_TRAVEL if up is None else up,
        LEGACY_DEFAULT_TRAVEL if down is None else down,
    )
    if times == (LEGACY_DEFAULT_TRAVEL, LEGACY_DEFAULT_TRAVEL):
        return None
    return times


def _seconds(value: Any) -> float | None:
    """Return a usable travel time, or None.

    The attributes were typed in by hand, so a number may arrive as text.
    Zero or less would make the position estimate divide by zero.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            return None
    if not isinstance(value, (int, float)):
        return None
    seconds = float(value)
    if not 0 < seconds <= MAX_TRAVEL:
        return None
    return seconds
