"""DataUpdateCoordinator for PumpSpy."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import PumpSpyApi, PumpSpyAuthenticationError, PumpSpyConnectionError
from .const import DOMAIN


class PumpSpyCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch PumpSpy data once for all entities."""

    def __init__(self, hass: HomeAssistant, api: PumpSpyApi, interval) -> None:
        super().__init__(
            hass,
            logger=__import__("logging").getLogger(__name__),
            name=DOMAIN,
            update_interval=interval,
        )
        self.api = api

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.api.async_get_device()
        except PumpSpyAuthenticationError as err:
            raise UpdateFailed(f"Authentication failed: {err}") from err
        except PumpSpyConnectionError as err:
            raise UpdateFailed(str(err)) from err
