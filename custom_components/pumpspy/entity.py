"""Shared PumpSpy entity support."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PumpSpyCoordinator


class PumpSpyEntity(CoordinatorEntity[PumpSpyCoordinator]):
    """Base PumpSpy entity."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PumpSpyCoordinator, key: str) -> None:
        super().__init__(coordinator)
        device_id = coordinator.api.device_id
        self._attr_unique_id = f"{device_id}_{key}"

    @property
    def device_info(self) -> DeviceInfo:
        data = self.coordinator.data
        device_id = self.coordinator.api.device_id
        return DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            manufacturer="PumpSpy",
            model=data.get("device_types_name") or "Battery Backup System",
            name=data.get("user_nickname") or f"PumpSpy {device_id}",
        )
