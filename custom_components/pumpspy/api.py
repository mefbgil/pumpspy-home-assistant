"""Asynchronous client for the legacy PumpSpy cloud API."""

from __future__ import annotations

from typing import Any
from aiohttp import BasicAuth, ClientError, ClientResponseError, ClientSession, ClientTimeout

REQUEST_TIMEOUT = ClientTimeout(total=15)


class PumpSpyError(Exception):
    """Base PumpSpy client error."""


class PumpSpyAuthenticationError(PumpSpyError):
    """PumpSpy rejected the supplied credentials."""


class PumpSpyConnectionError(PumpSpyError):
    """PumpSpy could not be reached or returned invalid data."""

    def __init__(self, message: str, stage: str = "cannot_connect") -> None:
        super().__init__(message)
        self.stage = stage


class PumpSpyTransientError(PumpSpyConnectionError):
    """PumpSpy returned a temporary failure that should be backed off."""

    def __init__(
        self,
        message: str,
        stage: str = "cannot_connect",
        *,
        status: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message, stage)
        self.status = status
        self.retry_after = retry_after


def _retry_after(response) -> float | None:
    """Return a safe numeric Retry-After delay when one is supplied."""
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return min(3600.0, max(60.0, float(value)))
    except (TypeError, ValueError):
        return None


class PumpSpyApi:
    """Small API client that reuses an access token between polls."""

    def __init__(
        self,
        session: ClientSession,
        base_url: str,
        username: str,
        password: str,
        device_id: str | None = None,
    ) -> None:
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._username = username
        self._password = password
        self.device_id = device_id
        self._access_token: str | None = None

    async def async_authenticate(self) -> None:
        """Authenticate and retain the returned access token."""
        try:
            response = await self._session.post(
                f"{self._base_url}/oauth/token",
                auth=BasicAuth("IOS", "secret"),
                data={
                    "grant_type": "password",
                    "username": self._username,
                    "password": self._password,
                },
                timeout=REQUEST_TIMEOUT,
            )
            if response.status in (400, 401, 403):
                response.release()
                raise PumpSpyAuthenticationError("Invalid PumpSpy credentials")
            if response.status == 429 or response.status >= 500:
                status = response.status
                retry_after = _retry_after(response)
                response.release()
                raise PumpSpyTransientError(
                    f"PumpSpy login temporarily failed (HTTP {status})",
                    "auth_connect",
                    status=status,
                    retry_after=retry_after,
                )
            response.raise_for_status()
            body = await response.json(content_type=None)
        except (PumpSpyAuthenticationError, PumpSpyTransientError):
            raise
        except (ClientError, TimeoutError, ValueError) as err:
            raise PumpSpyTransientError(
                f"Authentication request failed: {type(err).__name__}",
                "auth_connect",
            ) from err

        token = body.get("access_token") if isinstance(body, dict) else None
        if not token:
            raise PumpSpyConnectionError(
                "Authentication response contained no access token", "auth_response"
            )
        self._access_token = str(token)

    async def _async_get_json(self, path: str, stage: str) -> Any:
        """GET JSON, refreshing the access token once when needed."""
        if self._access_token is None:
            await self.async_authenticate()

        for attempt in range(2):
            try:
                response = await self._session.get(
                    f"{self._base_url}{path}",
                    headers={
                        "Authorization": f"Bearer {self._access_token}",
                        "Accept": "application/json",
                        "Content-Type": "application/json",
                    },
                    timeout=REQUEST_TIMEOUT,
                )
                if response.status == 401 and attempt == 0:
                    response.release()
                    self._access_token = None
                    await self.async_authenticate()
                    continue
                if response.status in (401, 403):
                    response.release()
                    raise PumpSpyAuthenticationError("PumpSpy authorization failed")
                if response.status == 404:
                    response.release()
                    raise PumpSpyConnectionError("PumpSpy resource was not found", stage)
                if response.status == 429 or response.status >= 500:
                    status = response.status
                    retry_after = _retry_after(response)
                    response.release()
                    raise PumpSpyTransientError(
                        f"PumpSpy temporarily failed (HTTP {status})",
                        stage,
                        status=status,
                        retry_after=retry_after,
                    )
                response.raise_for_status()
                return await response.json(content_type=None)
            except (PumpSpyAuthenticationError, PumpSpyConnectionError):
                raise
            except ClientResponseError as err:
                raise PumpSpyConnectionError(
                    f"PumpSpy rejected the request (HTTP {err.status})", stage
                ) from err
            except (ClientError, TimeoutError, ValueError) as err:
                raise PumpSpyTransientError(
                    f"PumpSpy request failed: {type(err).__name__}", stage
                ) from err

        raise PumpSpyAuthenticationError("PumpSpy authorization failed")

    async def async_discover_devices(self) -> list[dict[str, Any]]:
        """Return all devices belonging to the authenticated account."""
        await self.async_authenticate()
        users = await self._async_get_json(
            f"/users/email/{self._username}", "account_lookup"
        )
        if not isinstance(users, list) or not users or not isinstance(users[0], dict):
            raise PumpSpyConnectionError(
                "PumpSpy returned no account for this email", "account_lookup"
            )
        uid = users[0].get("uid")
        if uid is None:
            raise PumpSpyConnectionError(
                "PumpSpy account response contained no user ID", "account_lookup"
            )

        locations = await self._async_get_json(
            f"/locations/uid/{uid}", "locations_lookup"
        )
        if not isinstance(locations, list):
            raise PumpSpyConnectionError(
                "PumpSpy returned an unexpected location response", "locations_lookup"
            )

        devices: list[dict[str, Any]] = []
        for location in locations:
            if not isinstance(location, dict) or location.get("lid") is None:
                continue
            location_devices = await self._async_get_json(
                f"/devices/lid/{location['lid']}", "devices_lookup"
            )
            if not isinstance(location_devices, list):
                continue
            for device in location_devices:
                if not isinstance(device, dict) or device.get("deviceid") is None:
                    continue
                enriched = device
                if device.get("iddevice_types") is None:
                    details = await self._async_get_json(
                        f"/devices/deviceid/{device['deviceid']}",
                        "device_details_lookup",
                    )
                    if (
                        isinstance(details, list)
                        and details
                        and isinstance(details[0], dict)
                    ):
                        enriched = {**device, **details[0]}
                devices.append(
                    {
                        **enriched,
                        "location_name": location.get("nickname") or "PumpSpy location",
                    }
                )
        return devices

    async def async_get_device(self) -> dict[str, Any]:
        """Return the current backup-battery-system payload."""
        if self.device_id is None:
            raise PumpSpyConnectionError("No PumpSpy device was selected")
        body = await self._async_get_json(
            f"/bbs/deviceid/{self.device_id}", "device_update"
        )
        if not isinstance(body, list) or not body or not isinstance(body[0], dict):
            raise PumpSpyConnectionError("PumpSpy returned an unexpected device response")
        return body[0]
