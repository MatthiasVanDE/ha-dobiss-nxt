"""Tests for the client's parsing, pairing and command shaping."""

from __future__ import annotations

import base64
import json

import pytest
from api.client import DobissClient
from api.const import Action
from api.models import as_int

from .test_models import FALLBACK_FRAME, _grid_frame


@pytest.fixture
def client() -> DobissClient:
    """Build a client that never touches the network in these tests."""
    return DobissClient("192.0.2.10", "s3cr3t", session=object())


def _decode(segment: str) -> dict:
    """Decode one base64url JWT segment."""
    padded = segment + "=" * (-len(segment) % 4)
    return json.loads(base64.urlsafe_b64decode(padded))


def test_token_carries_a_real_expiry(client: DobissClient) -> None:
    """The server enforces exp; a token without it never expires."""
    header, payload, signature = client._bearer().split(".")
    assert _decode(header)["alg"] == "HS256"
    claims = _decode(payload)
    assert claims["exp"] > claims["iat"]
    assert signature


def test_token_is_reused_until_it_nears_expiry(client: DobissClient) -> None:
    """A fresh token per request would be pointless work."""
    assert client._bearer() == client._bearer()


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (None, None),
        (0, {"value": 0, "unit": "s"}),
        (120, {"value": 120, "unit": "s"}),
        # Over two minutes the server only accepts whole minutes.
        (121, {"value": 2, "unit": "min"}),
        (600, {"value": 10, "unit": "min"}),
        # And it caps at two hours.
        (99999, {"value": 120, "unit": "min"}),
    ],
)
def test_delay_shaping(seconds, expected) -> None:
    """Delays are expressed the way the API documents them."""
    assert DobissClient._delay(seconds) == expected


def test_discovery_builds_the_registry(client: DobissClient, discover_payload) -> None:
    """Group 0 is skipped, everything else becomes an object."""
    outputs: dict = {}
    from api.models import DobissOutput, SubjectInfo

    for group in discover_payload["groups"]:
        meta = group["group"]
        if as_int(meta["id"]) == 0:
            continue
        for raw in group["subjects"]:
            info = SubjectInfo.from_payload(raw, meta)
            outputs[info.key] = DobissOutput(info)

    # The unassigned relay in group 0 is not offered to Home Assistant.
    assert (0, 19) not in outputs
    assert (2, 7) in outputs
    assert outputs[(3, 2)].info.dimmable is True
    # dimmable "0" must not become True.
    assert outputs[(3, 3)].info.dimmable is False


def test_cover_pairing_prefers_the_lock_field(discover_payload) -> None:
    """The lock field is authoritative and survives typos in names."""
    from api.models import DobissOutput, SubjectInfo

    outputs = {}
    for group in discover_payload["groups"]:
        meta = group["group"]
        if as_int(meta["id"]) == 0:
            continue
        for raw in group["subjects"]:
            info = SubjectInfo.from_payload(raw, meta)
            outputs[info.key] = DobissOutput(info)

    covers = DobissClient._match_covers(outputs)
    by_name = {cover.name: cover for cover in covers.values()}

    assert "Living room shutter" in by_name
    paired = by_name["Living room shutter"]
    assert paired.up.info.channel == 9
    assert paired.down.info.channel == 8
    assert paired.unique_id == "dobissid_7_9-dobissid_7_8"


def test_cover_pairing_falls_back_to_names(discover_payload) -> None:
    """Servers older than NXT 3.0 leave the lock field empty."""
    from api.models import DobissOutput, SubjectInfo

    outputs = {}
    for group in discover_payload["groups"]:
        meta = group["group"]
        if as_int(meta["id"]) == 0:
            continue
        for raw in group["subjects"]:
            info = SubjectInfo.from_payload(raw, meta)
            outputs[info.key] = DobissOutput(info)

    covers = DobissClient._match_covers(outputs)
    names = {cover.name for cover in covers.values()}
    # "Roof window open" and "Roof window dicht" have no locks, so they can
    # only be matched on the Dutch suffix pair the installer used.
    assert "Roof window" in names
    by_name = {cover.name: cover for cover in covers.values()}
    assert by_name["Roof window"].is_velux
    assert by_name["Roof window"].is_window
    assert not by_name["Living room shutter"].is_velux


UP, DOWN, PLUG = 3, 4, 1


def _pairs(*subjects: tuple[str, int, int, int, int | None]) -> set[str]:
    """Pair outputs given as (name, address, channel, icon, lock)."""
    from api.models import DobissOutput, SubjectInfo

    outputs = {}
    for name, address, channel, icon, lock in subjects:
        info = SubjectInfo.from_payload(
            {
                "name": name,
                "address": str(address),
                "channel": str(channel),
                "type": "1",
                "icons_id": str(icon),
                "settings": {"locks": [lock, None]},
            },
            {"id": 1, "name": "Rolluiken"},
        )
        outputs[info.key] = DobissOutput(info)
    return set(DobissClient._match_covers(outputs))


def test_a_lock_pairs_whatever_icon_the_partner_has() -> None:
    """The original integration took the lock partner as it was."""
    assert _pairs(
        ("Rolluik keuken", 7, 9, UP, 8),
        ("Rolluik keuken", 7, 8, PLUG, 9),
    ) == {"dobissid_7_9-dobissid_7_8"}


def test_a_name_never_takes_a_partner_a_lock_points_to() -> None:
    """Locks are settled first, whatever order the outputs come in."""
    assert _pairs(
        ("Rolluik", 8, 5, UP, None),
        ("Rolluik", 8, 0, DOWN, 1),
        ("Rolluik", 7, 0, DOWN, None),
        ("Rolluik", 8, 1, UP, 0),
    ) == {"dobissid_8_1-dobissid_8_0", "dobissid_8_5-dobissid_7_0"}


def test_names_prefer_the_exact_spelling() -> None:
    """The original integration compared letter for letter."""
    assert _pairs(
        ("Rolluik Keuken", 7, 1, UP, None),
        ("rolluik keuken", 7, 0, DOWN, None),
        ("Rolluik Keuken", 7, 2, DOWN, None),
    ) == {"dobissid_7_1-dobissid_7_2"}


def test_names_prefer_the_same_module() -> None:
    """Two covers with the same name each keep the relay next to them."""
    assert _pairs(
        ("Rolluik", 8, 1, UP, None),
        ("Rolluik", 7, 0, DOWN, None),
        ("Rolluik", 8, 0, DOWN, None),
    ) == {"dobissid_8_1-dobissid_8_0"}


def test_a_lock_onto_itself_falls_back_to_names() -> None:
    """A lock that names the up output's own channel says nothing."""
    assert _pairs(
        ("Rolluik", 7, 1, UP, 1),
        ("Rolluik", 7, 0, DOWN, None),
    ) == {"dobissid_7_1-dobissid_7_0"}


def test_two_up_outputs_locked_together_make_one_cover() -> None:
    """Each relay drives at most one cover."""
    assert _pairs(
        ("Rolluik", 7, 1, UP, 2),
        ("Rolluik", 7, 2, UP, 1),
    ) == {"dobissid_7_1-dobissid_7_2"}


def test_status_is_applied_and_nulls_are_skipped(
    client: DobissClient, discover_payload, status_payload
) -> None:
    """A null channel leaves the entity alone instead of raising."""
    from api.models import DobissOutput, SubjectInfo

    for group in discover_payload["groups"]:
        meta = group["group"]
        if as_int(meta["id"]) == 0:
            continue
        for raw in group["subjects"]:
            info = SubjectInfo.from_payload(raw, meta)
            client.outputs[info.key] = DobissOutput(info)

    client._apply(status_payload["status"])

    assert client.outputs[(2, 7)].is_on is True
    assert client.outputs[(3, 2)].value == 60
    assert client.outputs[(206, 3)].is_on is True
    assert client.outputs[(203, 1)].is_on is True
    # The energy element rode along in the same frame.
    assert client.energy.power_usage == 189.0
    assert client.energy.peak_month == 5.33
    assert client.notifications == {"1": "0"}
    assert client.alarm == {"1": {"status": 0}}


def test_a_handshake_frame_is_not_status(client: DobissClient) -> None:
    """The websocket greets us with a WAMP welcome that is not state."""
    client._apply([0, "session-id", 1, "Ratchet/0.4.4"])
    assert not client.energy.has_data


def test_subscriptions_only_fire_for_their_own_key(
    client: DobissClient, discover_payload
) -> None:
    """A hundred entities must not all redraw on every frame."""
    from api.models import DobissOutput, SubjectInfo

    for group in discover_payload["groups"]:
        meta = group["group"]
        if as_int(meta["id"]) == 0:
            continue
        for raw in group["subjects"]:
            info = SubjectInfo.from_payload(raw, meta)
            client.outputs[info.key] = DobissOutput(info)

    # Establish a baseline first: going from "we do not know" to "off" is
    # itself a change, and should be reported.
    client._apply({"2": [0] * 12})

    seen: list[str] = []
    client.subscribe([(2, 7)], lambda: seen.append("hallway"))
    client.subscribe([(2, 8)], lambda: seen.append("socket"))

    client._apply({"2": [0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0]})
    assert seen == ["hallway"]

    # And an identical frame changes nothing at all.
    client._apply({"2": [0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0]})
    assert seen == ["hallway"]


def test_unsubscribing_stops_the_callbacks(client: DobissClient) -> None:
    """Removing an entity must not leave a dangling listener."""
    from api.models import DobissOutput, SubjectInfo

    info = SubjectInfo.from_payload(
        {"name": "x", "address": "2", "channel": "0", "type": "8", "icons_id": "0"},
        {"id": 5, "name": "g"},
    )
    client.outputs[info.key] = DobissOutput(info)

    seen: list[int] = []
    unsubscribe = client.subscribe([info.key], lambda: seen.append(1))
    client._apply({"2": [1]})
    unsubscribe()
    client._apply({"2": [0]})
    assert len(seen) == 1


def test_action_enum_values_match_the_documentation() -> None:
    """These ids are what the server acts on; a typo is silent breakage."""
    assert Action.OFF == 0
    assert Action.ON == 1
    assert Action.TOGGLE == 2
    assert Action.ON_FROM_PIR == 9
    assert Action.ACTIVATE_CALENDAR == 110


def test_grid_meter_listeners_hear_each_change_once(client: DobissClient) -> None:
    """Losing and regaining the grid meter is news once, not on every frame."""
    heard: list[bool] = []
    remove = client.add_grid_meter_listener(heard.append)

    client._apply({"209": _grid_frame()})
    assert heard == []

    client._apply({"209": FALLBACK_FRAME})
    client._apply({"209": FALLBACK_FRAME})
    assert heard == [False]

    client._apply({"209": _grid_frame()})
    assert heard == [False, True]

    remove()
    client._apply({"209": FALLBACK_FRAME})
    assert heard == [False, True]


def test_a_failing_grid_meter_listener_does_not_stop_the_others(
    client: DobissClient,
) -> None:
    """One broken listener must not keep the news from the rest."""
    heard: list[bool] = []

    def _broken(_present: bool) -> None:
        raise RuntimeError("boom")

    client.add_grid_meter_listener(_broken)
    client.add_grid_meter_listener(heard.append)
    client._apply({"209": FALLBACK_FRAME})
    assert heard == [False]
