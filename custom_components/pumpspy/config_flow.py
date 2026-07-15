"""Config flow for PumpSpy."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import PumpSpyApi, PumpSpyAuthenticationError, PumpSpyConnectionError
from .const import (
    CONF_BASE_URL,
    CONF_BATTERY_LOW_PERCENT,
    CONF_DEVICE_ID,
    CONF_DEVICE_TYPE,
    CONF_SCAN_INTERVAL,
    DEFAULT_BASE_URL,
    DEFAULT_BATTERY_LOW_PERCENT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MIN_SCAN_INTERVAL,
    SUPPORTED_DEVICE_TYPE,
)


class PumpSpyConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a PumpSpy config flow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize transient account discovery state."""
        self._account_data: dict = {}
        self._devices: dict[str, dict] = {}

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            api = PumpSpyApi(
                async_get_clientsession(self.hass),
                user_input[CONF_BASE_URL],
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
            )
            try:
                discovered = await api.async_discover_devices()
            except PumpSpyAuthenticationError:
                errors["base"] = "invalid_auth"
            except PumpSpyConnectionError:
                errors["base"] = "cannot_connect"
            else:
                supported = [
                    device
                    for device in discovered
                    if str(device.get("iddevice_types")) == str(SUPPORTED_DEVICE_TYPE)
                ]
                if not supported:
                    errors["base"] = "no_supported_devices"
                else:
                    self._account_data = dict(user_input)
                    self._devices = {
                        str(device["deviceid"]): device for device in supported
                    }
                    return await self.async_step_device()

        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Optional(CONF_BASE_URL, default=DEFAULT_BASE_URL): str,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders={"base_url": DEFAULT_BASE_URL},
        )

    async def async_step_device(self, user_input=None) -> ConfigFlowResult:
        """Let the user select a discovered battery-backup device."""
        if not self._devices:
            return self.async_abort(reason="discovery_expired")

        if user_input is not None:
            device_id = str(user_input[CONF_DEVICE_ID])
            device = self._devices.get(device_id)
            if device is None:
                return self.async_abort(reason="discovery_expired")
            await self.async_set_unique_id(device_id)
            self._abort_if_unique_id_configured()
            device_name = device.get("device_types_name") or "Battery Backup System"
            location_name = device.get("location_name") or "PumpSpy"
            return self.async_create_entry(
                title=f"{location_name} {device_name}",
                data={
                    **self._account_data,
                    CONF_DEVICE_ID: device_id,
                    CONF_DEVICE_TYPE: device.get("iddevice_types"),
                },
            )

        options = [
            selector.SelectOptionDict(
                value=device_id,
                label=(
                    f"{device.get('location_name') or 'PumpSpy'} — "
                    f"{device.get('device_types_name') or 'Battery Backup System'} "
                    f"({device_id})"
                ),
            )
            for device_id, device in self._devices.items()
        ]
        return self.async_show_form(
            step_id="device",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_DEVICE_ID): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=options,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return PumpSpyOptionsFlow()


class PumpSpyOptionsFlow(OptionsFlow):
    """Configure polling and battery warning thresholds."""

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_SCAN_INTERVAL,
                        default=current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL)),
                    vol.Optional(
                        CONF_BATTERY_LOW_PERCENT,
                        default=current.get(
                            CONF_BATTERY_LOW_PERCENT, DEFAULT_BATTERY_LOW_PERCENT
                        ),
                    ): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
                }
            ),
        )
