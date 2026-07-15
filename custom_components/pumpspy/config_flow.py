"""Config flow for PumpSpy."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME, CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import PumpSpyApi, PumpSpyAuthenticationError, PumpSpyConnectionError
from .const import (
    CONF_BASE_URL,
    CONF_BATTERY_LOW_PERCENT,
    CONF_DEVICE_ID,
    CONF_SCAN_INTERVAL,
    DEFAULT_BASE_URL,
    DEFAULT_BATTERY_LOW_PERCENT,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)


class PumpSpyConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a PumpSpy config flow."""

    VERSION = 1

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            device_id = str(user_input[CONF_DEVICE_ID]).strip()
            await self.async_set_unique_id(device_id)
            self._abort_if_unique_id_configured()
            api = PumpSpyApi(
                async_get_clientsession(self.hass),
                user_input[CONF_BASE_URL],
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
                device_id,
            )
            try:
                current = await api.async_get_device()
            except PumpSpyAuthenticationError:
                errors["base"] = "invalid_auth"
            except PumpSpyConnectionError:
                errors["base"] = "cannot_connect"
            else:
                title = current.get("user_nickname") or user_input[CONF_NAME]
                return self.async_create_entry(
                    title=str(title),
                    data={**user_input, CONF_DEVICE_ID: device_id},
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Required(CONF_DEVICE_ID): str,
                vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
                vol.Optional(CONF_BASE_URL, default=DEFAULT_BASE_URL): str,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders={"base_url": DEFAULT_BASE_URL},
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
