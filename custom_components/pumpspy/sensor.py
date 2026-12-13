"""Sensor entities for PumpSpy."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfElectricPotential,
    UnitOfTime,
)

from . import PumpSpyConfigEntry
from .binary_sensor import active_alerts, health_state
from .const import CONF_BATTERY_LOW_PERCENT, DEFAULT_BATTERY_LOW_PERCENT
from .entity import PumpSpyEntity


def _timestamp(value: Any) -> datetime | None:
    if not isinstance(value, (int, float)) or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def _seconds(value: Any) -> float | None:
    return round(value / 1000, 1) if isinstance(value, (int, float)) else None


def _volts(value: Any) -> float | None:
    return round(value / 1000, 3) if isinstance(value, (int, float)) else None


@dataclass(frozen=True, kw_only=True)
class PumpSpySensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]


SENSORS = (
    PumpSpySensorDescription(key="rssi", translation_key="rssi", native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT, device_class=SensorDeviceClass.SIGNAL_STRENGTH, icon="mdi:wifi-strength-2", value_fn=lambda d: d.get("last_rssi")),
    PumpSpySensorDescription(key="battery_percentage", translation_key="battery_percentage", native_unit_of_measurement=PERCENTAGE, device_class=SensorDeviceClass.BATTERY, value_fn=lambda d: d.get("battery_charge_percentage")),
    PumpSpySensorDescription(key="battery_voltage", translation_key="battery_voltage", native_unit_of_measurement=UnitOfElectricPotential.VOLT, device_class=SensorDeviceClass.VOLTAGE, value_fn=lambda d: _volts(d.get("battery_voltage"))),
    PumpSpySensorDescription(key="battery_estimated_life", translation_key="battery_estimated_life", native_unit_of_measurement=PERCENTAGE, device_class=SensorDeviceClass.BATTERY, icon="mdi:battery-clock", value_fn=lambda d: d.get("battery_estimated_life")),
    PumpSpySensorDescription(key="battery_last_test", translation_key="battery_last_test", device_class=SensorDeviceClass.TIMESTAMP, icon="mdi:clipboard-text-clock", value_fn=lambda d: _timestamp(d.get("battery_tested_time"))),
    PumpSpySensorDescription(key="battery_last_update", translation_key="battery_last_update", device_class=SensorDeviceClass.TIMESTAMP, icon="mdi:update", value_fn=lambda d: _timestamp(d.get("battery_updated"))),
    PumpSpySensorDescription(key="main_last_cycle", translation_key="main_last_cycle", device_class=SensorDeviceClass.TIMESTAMP, icon="mdi:history", value_fn=lambda d: _timestamp(d.get("lastcycletime"))),
    PumpSpySensorDescription(key="main_cycle_duration", translation_key="main_cycle_duration", native_unit_of_measurement=UnitOfTime.SECONDS, device_class=SensorDeviceClass.DURATION, icon="mdi:timer-outline", value_fn=lambda d: _seconds(d.get("cycleduration"))),
    PumpSpySensorDescription(key="main_cycles_today", translation_key="main_cycles_today", native_unit_of_measurement="cycles", state_class=SensorStateClass.TOTAL_INCREASING, icon="mdi:counter", value_fn=lambda d: d.get("cyclestoday")),
    PumpSpySensorDescription(key="backup_last_cycle", translation_key="backup_last_cycle", device_class=SensorDeviceClass.TIMESTAMP, icon="mdi:history", value_fn=lambda d: _timestamp(d.get("backup_lastcycletime"))),
    PumpSpySensorDescription(key="backup_cycle_duration", translation_key="backup_cycle_duration", native_unit_of_measurement=UnitOfTime.SECONDS, device_class=SensorDeviceClass.DURATION, icon="mdi:timer-outline", value_fn=lambda d: _seconds(d.get("backup_cycleduration"))),
    PumpSpySensorDescription(key="backup_cycles_today", translation_key="backup_cycles_today", native_unit_of_measurement="cycles", state_class=SensorStateClass.TOTAL_INCREASING, icon="mdi:counter", value_fn=lambda d: d.get("backup_cyclestoday")),
)


async def async_setup_entry(hass, entry: PumpSpyConfigEntry, async_add_entities) -> None:
    coordinator = entry.runtime_data
    threshold = (entry.data | entry.options).get(CONF_BATTERY_LOW_PERCENT, DEFAULT_BATTERY_LOW_PERCENT)
    async_add_entities([PumpSpySensor(coordinator, description) for description in SENSORS] + [PumpSpyHealthSensor(coordinator, threshold)])


class PumpSpySensor(PumpSpyEntity, SensorEntity):
    entity_description: PumpSpySensorDescription

    def __init__(self, coordinator, description) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self):
        return self.entity_description.value_fn(self.coordinator.data)


class PumpSpyHealthSensor(PumpSpyEntity, SensorEntity):
    _attr_translation_key = "health_state"
    _attr_icon = "mdi:shield-alert"

    def __init__(self, coordinator, threshold: float) -> None:
        super().__init__(coordinator, "health_state")
        self._threshold = threshold

    @property
    def native_value(self) -> str:
        return health_state(self.coordinator.data, self._threshold)[0]

    @property
    def extra_state_attributes(self):
        state, reason = health_state(self.coordinator.data, self._threshold)
        metadata = self.coordinator.data.get("_pumpspy_meta", {})
        return {
            "reason": reason,
            "active_alerts": active_alerts(self.coordinator.data, self._threshold),
            "worst_state": state,
            "cloud_data_stale": metadata.get("stale", False),
            "last_success": metadata.get("last_success"),
            "stale_age_seconds": metadata.get("stale_age_seconds", 0),
            "consecutive_failures": metadata.get("consecutive_failures", 0),
            "poll_interval_seconds": metadata.get("poll_interval_seconds"),
            "last_error": metadata.get("last_error"),
        }
