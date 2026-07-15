"""PumpSpy integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import PumpSpyApi
from .const import (
    CONF_BASE_URL,
    CONF_DEVICE_ID,
    CONF_SCAN_INTERVAL,
    DEFAULT_BASE_URL,
    DEFAULT_SCAN_INTERVAL,
    PLATFORMS,
    update_interval,
)
from .coordinator import PumpSpyCoordinator

type PumpSpyConfigEntry = ConfigEntry[PumpSpyCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: PumpSpyConfigEntry) -> bool:
    """Set up PumpSpy from a config entry."""
    data = entry.data | entry.options
    api = PumpSpyApi(
        async_get_clientsession(hass),
        data.get(CONF_BASE_URL, DEFAULT_BASE_URL),
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
        entry.data[CONF_DEVICE_ID],
    )
    coordinator = PumpSpyCoordinator(
        hass,
        api,
        update_interval(data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PumpSpyConfigEntry) -> bool:
    """Unload PumpSpy."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_entry(hass: HomeAssistant, entry: PumpSpyConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
