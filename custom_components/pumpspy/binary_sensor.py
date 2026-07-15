"""Problem binary sensors for PumpSpy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity, BinarySensorEntityDescription

from . import PumpSpyConfigEntry
from .const import CONF_BATTERY_LOW_PERCENT, DEFAULT_BATTERY_LOW_PERCENT
from .entity import PumpSpyEntity


@dataclass(frozen=True, kw_only=True)
class PumpSpyAlertDescription(BinarySensorEntityDescription):
    severity: str
    inverted: bool = False


ALERTS = (
    PumpSpyAlertDescription(key="connected", translation_key="connected", severity="high", inverted=True, icon="mdi:cloud-alert"),
    PumpSpyAlertDescription(key="high_water_alert", translation_key="high_water_alert", severity="critical", icon="mdi:water-alert"),
    PumpSpyAlertDescription(key="ac_power_loss", translation_key="ac_power_loss", severity="high", icon="mdi:power-plug-off"),
    PumpSpyAlertDescription(key="excessive_current", translation_key="excessive_current", severity="high", icon="mdi:flash-alert"),
    PumpSpyAlertDescription(key="excessive_run_time", translation_key="excessive_run_time", severity="medium", icon="mdi:timer-alert"),
    PumpSpyAlertDescription(key="battery_charge_level", translation_key="battery_charge_level", severity="high", inverted=True, icon="mdi:battery-alert"),
    PumpSpyAlertDescription(key="backup_excessive_run_time", translation_key="backup_excessive_run_time", severity="medium", icon="mdi:timer-sand"),
    PumpSpyAlertDescription(key="backup_excessive_current", translation_key="backup_excessive_current", severity="high", icon="mdi:flash-alert"),
    PumpSpyAlertDescription(key="primary_pump_failure", translation_key="primary_pump_failure", severity="critical", icon="mdi:pump-off"),
    PumpSpyAlertDescription(key="backup_pump_failure", translation_key="backup_pump_failure", severity="high", icon="mdi:pump-off"),
)


def _problem(data: dict[str, Any], description: PumpSpyAlertDescription, threshold: float = DEFAULT_BATTERY_LOW_PERCENT) -> bool:
    item = data.get(description.key)
    raw = item.get("state") if isinstance(item, dict) else None
    problem = raw == (0 if description.inverted else 1) if raw is not None else False
    if description.key == "battery_charge_level":
        percentage = data.get("battery_charge_percentage")
        if isinstance(percentage, (int, float)):
            problem = problem or percentage < threshold
    return problem


def active_alerts(data: dict[str, Any], threshold: float = DEFAULT_BATTERY_LOW_PERCENT) -> list[str]:
    return [d.translation_key or d.key for d in ALERTS if _problem(data, d, threshold)]


def health_state(data: dict[str, Any], threshold: float = DEFAULT_BATTERY_LOW_PERCENT) -> tuple[str, str]:
    active = [d for d in ALERTS if _problem(data, d, threshold)]
    if not active:
        return "ok", "All systems normal"
    state = "critical" if any(d.severity == "critical" for d in active) else "alert" if any(d.severity == "high" for d in active) else "warning"
    names = [d.translation_key or d.key for d in active]
    return state, "; ".join(name.replace("_", " ").title() for name in names)


async def async_setup_entry(hass, entry: PumpSpyConfigEntry, async_add_entities) -> None:
    threshold = (entry.data | entry.options).get(CONF_BATTERY_LOW_PERCENT, DEFAULT_BATTERY_LOW_PERCENT)
    async_add_entities([PumpSpyAlert(entry.runtime_data, description, threshold) for description in ALERTS])


class PumpSpyAlert(PumpSpyEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    entity_description: PumpSpyAlertDescription

    def __init__(self, coordinator, description, threshold) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._threshold = threshold

    @property
    def is_on(self) -> bool:
        return _problem(self.coordinator.data, self.entity_description, self._threshold)

    @property
    def extra_state_attributes(self):
        item = self.coordinator.data.get(self.entity_description.key)
        return {
            "severity": self.entity_description.severity,
            "message": item.get("message") if isinstance(item, dict) else None,
            "raw_state": item.get("state") if isinstance(item, dict) else None,
        }
