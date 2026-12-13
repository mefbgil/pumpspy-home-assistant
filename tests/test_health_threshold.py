"""Regression tests for PumpSpy battery threshold handling."""
import unittest

from custom_components.pumpspy.binary_sensor import ALERTS, _problem
from custom_components.pumpspy.sensor import PumpSpyHealthSensor


class BatteryThresholdTests(unittest.TestCase):
    def test_aggregate_matches_individual_battery_alert(self):
        battery = next(item for item in ALERTS if item.key == "battery_charge_level")
        for threshold, charge, expected in (
            (50, 45, True), (50, 50, False), (50, 60, False),
            (20, 25, False), (30, 25, True),
        ):
            with self.subTest(threshold=threshold, charge=charge):
                data = {"battery_charge_percentage": charge,
                        "battery_charge_level": {"state": 1}}
                sensor = object.__new__(PumpSpyHealthSensor)
                from types import SimpleNamespace
                sensor.coordinator = SimpleNamespace(data=data)
                sensor._threshold = threshold
                self.assertEqual(_problem(data, battery, threshold), expected)
                self.assertEqual(sensor.native_value, "alert" if expected else "ok")
                self.assertEqual(bool(sensor.extra_state_attributes["active_alerts"]), expected)
                self.assertEqual(sensor.extra_state_attributes["worst_state"], sensor.native_value)
