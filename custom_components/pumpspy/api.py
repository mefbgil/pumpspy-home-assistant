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


class PumpSpyApi:
    """Small API client that reuses an access token between polls."""

    def __init__(
        self,
        session: ClientSession,
        base_url: str,
        username: str,
        password: str,
        device_id: str,
    ) -> None:
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._username = username
        self._password = password
        self.device_id = device_id
        self._access_token: str | None = None

    async def _authenticate(self) -> None:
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
            response.raise_for_status()
            body = await response.json(content_type=None)
        except PumpSpyAuthenticationError:
            raise
        except (ClientError, ValueError) as err:
            raise PumpSpyConnectionError(f"Authentication request failed: {err}") from err

        token = body.get("access_token") if isinstance(body, dict) else None
        if not token:
            raise PumpSpyConnectionError("Authentication response contained no access token")
        self._access_token = str(token)

    async def async_get_device(self) -> dict[str, Any]:
        """Return the current backup-battery-system payload."""
        if self._access_token is None:
            await self._authenticate()

        for attempt in range(2):
            try:
                response = await self._session.get(
                    f"{self._base_url}/bbs/deviceid/{self.device_id}",
                    headers={"Authorization": f"Bearer {self._access_token}"},
                    timeout=REQUEST_TIMEOUT,
                )
                if response.status == 401 and attempt == 0:
                    response.release()
                    self._access_token = None
                    await self._authenticate()
                    continue
                if response.status in (401, 403):
                    response.release()
                    raise PumpSpyAuthenticationError("PumpSpy authorization failed")
                if response.status == 404:
                    response.release()
                    raise PumpSpyConnectionError("PumpSpy device was not found")
                response.raise_for_status()
                body = await response.json(content_type=None)
            except (PumpSpyAuthenticationError, PumpSpyConnectionError):
                raise
            except (ClientResponseError, ClientError, ValueError) as err:
                raise PumpSpyConnectionError(f"Device request failed: {err}") from err

            if not isinstance(body, list) or not body or not isinstance(body[0], dict):
                raise PumpSpyConnectionError("PumpSpy returned an unexpected device response")
            return body[0]

        raise PumpSpyAuthenticationError("PumpSpy authorization failed")
