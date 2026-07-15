"""DataUpdateCoordinator for PumpSpy."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import random
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    PumpSpyApi,
    PumpSpyAuthenticationError,
    PumpSpyConnectionError,
    PumpSpyTransientError,
)
from .const import DOMAIN, MAX_BACKOFF_SECONDS, STALE_GRACE_SECONDS

_LOGGER = logging.getLogger(__name__)
META_KEY = "_pumpspy_meta"


class PumpSpyCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch PumpSpy data once for all entities."""

    def __init__(self, hass: HomeAssistant, api: PumpSpyApi, interval) -> None:
        self._normal_interval = interval
        self._last_success_monotonic: float | None = None
        self._last_success_utc: datetime | None = None
        self.consecutive_failures = 0
        self.last_error: str | None = None
        super().__init__(
            hass,
            logger=_LOGGER,
            name=DOMAIN,
            update_interval=interval,
            always_update=False,
        )
        self.api = api

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            current = await self.api.async_get_device()
        except PumpSpyAuthenticationError as err:
            raise ConfigEntryAuthFailed(f"Authentication failed: {err}") from err
        except PumpSpyTransientError as err:
            return self._handle_transient_failure(err)
        except PumpSpyConnectionError as err:
            raise UpdateFailed(str(err)) from err

        self.consecutive_failures = 0
        self.last_error = None
        self.update_interval = self._normal_interval
        self._last_success_monotonic = time.monotonic()
        self._last_success_utc = datetime.now(timezone.utc)
        return self._with_metadata(current, stale=False)

    def _handle_transient_failure(
        self, err: PumpSpyTransientError
    ) -> dict[str, Any]:
        """Back off while preserving recent last-known-good readings."""
        self.consecutive_failures += 1
        status = f"HTTP {err.status}" if err.status is not None else type(err).__name__
        self.last_error = f"{status}: {err}"

        normal_seconds = int(self._normal_interval.total_seconds())
        calculated = normal_seconds * (2**self.consecutive_failures)
        calculated = min(MAX_BACKOFF_SECONDS, calculated)
        delay = err.retry_after if err.retry_after is not None else calculated
        if err.retry_after is None:
            delay *= random.uniform(0.9, 1.1)
        delay = max(60, min(MAX_BACKOFF_SECONDS, round(delay)))

        stale_age = self._stale_age_seconds()
        if stale_age is not None and stale_age < STALE_GRACE_SECONDS:
            remaining_grace = STALE_GRACE_SECONDS - stale_age
            delay = min(delay, max(60, round(remaining_grace)))
            self.update_interval = timedelta(seconds=delay)
            _LOGGER.warning(
                "PumpSpy temporary failure (%s); retaining last data and retrying in %s seconds",
                status,
                delay,
            )
            previous = {
                key: value for key, value in (self.data or {}).items() if key != META_KEY
            }
            return self._with_metadata(previous, stale=True)

        self.update_interval = timedelta(seconds=delay)
        raise UpdateFailed(
            f"PumpSpy has been unavailable beyond the stale-data grace period: {err}",
            retry_after=delay,
        ) from err

    def _stale_age_seconds(self) -> float | None:
        if self._last_success_monotonic is None:
            return None
        return max(0.0, time.monotonic() - self._last_success_monotonic)

    def _with_metadata(
        self, payload: dict[str, Any], *, stale: bool
    ) -> dict[str, Any]:
        result = dict(payload)
        result[META_KEY] = {
            "stale": stale,
            "last_success": (
                self._last_success_utc.isoformat()
                if self._last_success_utc is not None
                else None
            ),
            "stale_age_seconds": (
                round(self._stale_age_seconds() or 0) if stale else 0
            ),
            "consecutive_failures": self.consecutive_failures,
            "poll_interval_seconds": round(self.update_interval.total_seconds()),
            "last_error": self.last_error,
        }
        return result
