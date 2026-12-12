"""The Dobiss NXT integration."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.restore_state import async_get as async_get_restore_state

from .api import Action, DobissError
from .const import (
    ATTR_ACTION,
    ATTR_ADDRESS,
    ATTR_CHANNEL,
    ATTR_CONDITION_ID,
    ATTR_CONDITION_STATE,
    ATTR_DELAY_OFF,
    ATTR_DELAY_ON,
    ATTR_OPTION1,
    ATTR_OPTION2,
    CONF_COVER_CLOSE_TIME,
    CONF_COVER_MODE,
    CONF_COVER_OVERRIDES,
    CONF_COVER_TRAVEL_DOWN,
    CONF_COVER_TRAVEL_UP,
    COVER_MODE_POSITION,
    DOMAIN,
    PLATFORMS,
    SERVICE_ACTION,
    SERVICE_REFRESH,
)
from .coordinator import DobissConfigEntry, DobissHub
from .legacy import (
    END_POSITION_CLOSE_TIME,
    has_legacy_travel_times,
    legacy_travel_times,
    reports_end_position,
    uses_timed_covers,
)

_LOGGER = logging.getLogger(__name__)

ACTION_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ADDRESS): vol.All(vol.Coerce(int), vol.Range(min=0, max=255)),
        vol.Required(ATTR_CHANNEL): vol.All(vol.Coerce(int), vol.Range(min=0, max=255)),
        vol.Required(ATTR_ACTION): vol.All(vol.Coerce(int), vol.Range(min=0, max=255)),
        vol.Optional(ATTR_OPTION1): vol.Coerce(int),
        vol.Optional(ATTR_OPTION2): vol.Coerce(int),
        vol.Optional(ATTR_DELAY_ON): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Optional(ATTR_DELAY_OFF): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Optional(ATTR_CONDITION_ID): vol.Coerce(int),
        vol.Optional(ATTR_CONDITION_STATE, default=True): cv.boolean,
    }
)

REFRESH_SCHEMA = vol.Schema({})


def _hubs(hass: HomeAssistant) -> list[DobissHub]:
    """Every loaded Dobiss hub."""
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if getattr(entry, "runtime_data", None) is not None
    ]


async def async_setup_entry(hass: HomeAssistant, entry: DobissConfigEntry) -> bool:
    """Set up a Dobiss NXT server from a config entry."""
    hub = DobissHub(hass, entry)
    await hub.async_setup()
    entry.runtime_data = hub
    _async_take_over_legacy_covers(hass, entry, hub)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    _async_register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DobissConfigEntry) -> bool:
    """Unload a config entry and stop everything it started."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_shutdown()
        # The services belong to the integration, not to one entry.
        if not hass.config_entries.async_loaded_entries(DOMAIN):
            for service in (SERVICE_ACTION, SERVICE_REFRESH):
                hass.services.async_remove(DOMAIN, service)
    return unload_ok


@callback
def _async_take_over_legacy_covers(
    hass: HomeAssistant, entry: DobissConfigEntry, hub: DobissHub
) -> None:
    """Carry over the cover settings kesteraernoudt/dobiss kept elsewhere.

    The old integration's timed mode becomes position mode, its "always report
    the end position" switch becomes the shortest close time, and the travel
    times it kept in each cover's state attributes become per-cover travel
    times. The attributes can only be read from the state restored from the
    previous run, so this has to happen on the first start after switching:
    once this integration has run, the stored state no longer carries them.

    The mode and close time are only taken over while this integration's own
    cover options were never saved (there is no cover mode yet), and a travel
    time only for a cover that has none of its own, so nothing set here is ever
    overwritten. Runs before the platforms are set up, so the covers are built
    with the result, and before the update listener is attached, so the change
    does not trigger a reload.
    """
    options = dict(entry.options)
    taken_over: list[str] = []

    registry = er.async_get(hass)
    restore = async_get_restore_state(hass)
    last_attributes: dict[str, Mapping[str, Any]] = {}
    for cover in hub.client.covers.values():
        entity_id = registry.async_get_entity_id(
            Platform.COVER, DOMAIN, cover.unique_id
        )
        if entity_id is None:
            continue
        if (stored := _stored_state(restore, entity_id)) is not None:
            last_attributes[cover.unique_id] = stored.attributes

    if CONF_COVER_MODE not in options:
        saw_timed = any(map(has_legacy_travel_times, last_attributes.values()))
        if uses_timed_covers(options, saw_timed_covers=saw_timed):
            options[CONF_COVER_MODE] = COVER_MODE_POSITION
            taken_over.append("position mode")
        elif (
            reports_end_position(options)
            and options.get(CONF_COVER_CLOSE_TIME) != END_POSITION_CLOSE_TIME
        ):
            # The old switch overrode the close time, so it replaces it here.
            options[CONF_COVER_CLOSE_TIME] = END_POSITION_CLOSE_TIME
            taken_over.append("end position after every run")

    overrides = dict(options.get(CONF_COVER_OVERRIDES) or {})
    imported = 0
    for unique_id, attributes in last_attributes.items():
        if unique_id in overrides:
            continue
        if (times := legacy_travel_times(attributes)) is None:
            continue
        overrides[unique_id] = {
            CONF_COVER_TRAVEL_UP: times[0],
            CONF_COVER_TRAVEL_DOWN: times[1],
        }
        imported += 1

    if imported:
        options[CONF_COVER_OVERRIDES] = overrides
        taken_over.append(f"travel times of {imported} cover(s)")

    if taken_over:
        hass.config_entries.async_update_entry(entry, options=options)
        _LOGGER.info("Took over from kesteraernoudt/dobiss: %s", ", ".join(taken_over))


def _stored_state(restore: Any, entity_id: str) -> Any:
    """Return the state an entity had at the end of the previous run, if any.

    Home Assistant 2025.x keeps these in a dict keyed by entity id; newer
    versions look them up through the entity registry instead.
    """
    if hasattr(restore, "async_get_stored_state"):
        stored = restore.async_get_stored_state(entity_id)
    else:
        stored = getattr(restore, "last_states", {}).get(entity_id)
    return None if stored is None else stored.state


async def _async_options_updated(hass: HomeAssistant, entry: DobissConfigEntry) -> None:
    """Reload when the user changes the options."""
    await hass.config_entries.async_reload(entry.entry_id)


def _async_register_services(hass: HomeAssistant) -> None:
    """Register the integration-wide services once."""
    if hass.services.has_service(DOMAIN, SERVICE_ACTION):
        return

    async def _handle_action(call: ServiceCall) -> None:
        """Send a raw action to every configured server."""
        hubs = _hubs(hass)
        if not hubs:
            raise HomeAssistantError("No Dobiss NXT server is loaded")
        for hub in hubs:
            try:
                await hub.client.async_action(
                    call.data[ATTR_ADDRESS],
                    call.data[ATTR_CHANNEL],
                    Action(call.data[ATTR_ACTION])
                    if call.data[ATTR_ACTION] in iter(Action)
                    else call.data[ATTR_ACTION],
                    option1=call.data.get(ATTR_OPTION1),
                    option2=call.data.get(ATTR_OPTION2),
                    delay_on=call.data.get(ATTR_DELAY_ON),
                    delay_off=call.data.get(ATTR_DELAY_OFF),
                    condition_id=call.data.get(ATTR_CONDITION_ID),
                    condition_state=call.data.get(ATTR_CONDITION_STATE, True),
                )
            except DobissError as err:
                raise HomeAssistantError(f"Dobiss rejected the action: {err}") from err

    async def _handle_refresh(call: ServiceCall) -> None:
        """Ask every server for a full status."""
        for hub in _hubs(hass):
            try:
                await hub.client.async_refresh()
            except DobissError as err:
                raise HomeAssistantError(f"Dobiss refresh failed: {err}") from err

    hass.services.async_register(DOMAIN, SERVICE_ACTION, _handle_action, ACTION_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_REFRESH, _handle_refresh, REFRESH_SCHEMA
    )


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: DobissConfigEntry, device_entry: Any
) -> bool:
    """Allow removing a device that no longer exists in the Dobiss programming."""
    hub = entry.runtime_data
    known = {hub.server_device_id[1], f"energy_{hub.host}"}
    known |= {output.info.unique_id for output in hub.client.outputs.values()}
    known |= {
        f"climatecontrol_{zone.info.unique_id}"
        for zone in hub.client.temperature_zones.values()
    }
    return not any(
        identifier[1] in known
        for identifier in device_entry.identifiers
        if identifier[0] == DOMAIN
    )
