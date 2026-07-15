"""Constants for the PumpSpy integration."""

from datetime import timedelta

DOMAIN = "pumpspy"
DEFAULT_BASE_URL = "http://www.pumpspy.com:8081"
DEFAULT_SCAN_INTERVAL = 300
DEFAULT_BATTERY_LOW_PERCENT = 30
MIN_SCAN_INTERVAL = 60
MAX_BACKOFF_SECONDS = 3600
STALE_GRACE_SECONDS = 3600
SUPPORTED_DEVICE_TYPE = 3

CONF_DEVICE_ID = "device_id"
CONF_DEVICE_TYPE = "device_type"
CONF_BASE_URL = "base_url"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_BATTERY_LOW_PERCENT = "battery_low_percent"

PLATFORMS = ["sensor", "binary_sensor"]
UPDATE_TIMEOUT = 15

def update_interval(seconds: int) -> timedelta:
    """Return a bounded coordinator update interval."""
    return timedelta(seconds=max(MIN_SCAN_INTERVAL, seconds))
