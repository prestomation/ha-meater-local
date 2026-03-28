"""Constants for the Meater Local integration."""

from enum import Enum

DOMAIN = "meater_local"
PLATFORMS = ["sensor", "binary_sensor"]

# ─── Config entry keys ──────────────────────────────────────────
CONF_PROBE_NAME = "probe_name"
CONF_TIP_SENSOR = "tip_sensor"
CONF_AMBIENT_SENSOR = "ambient_sensor"
CONF_BATTERY_SENSOR = "battery_sensor"
CONF_TARGET_TEMP = "target_temp"
CONF_TEMP_UNIT = "temperature_unit"
CONF_AMBIENT_THRESHOLD = "ambient_threshold"

# ─── Entity attribute keys ────────────────────────────────────────
ATTR_TIP_TEMPERATURE = "tip_temperature"
ATTR_AMBIENT_TEMPERATURE = "ambient_temperature"
ATTR_TARGET_TEMPERATURE = "target_temperature"
ATTR_COOK_STATE = "cook_state"
ATTR_TIME_COOKING = "time_cooking"
ATTR_TIME_REMAINING = "time_remaining"
ATTR_PEAK_TEMPERATURE = "peak_temperature"
ATTR_TEMPERATURE_UNIT = "temperature_unit"
ATTR_BATTERY = "battery"
ATTR_RSSI = "rssi"
ATTR_REST_TIME_REMAINING = "rest_time_remaining"

# ─── Cook states ─────────────────────────────────────────────────
class CookState(str, Enum):
    IDLE = "idle"
    COOKING = "cooking"
    RESTING = "resting"
    DONE = "done"

# ─── Event types ──────────────────────────────────────────────────
EVENT_TARGET_REACHED = "meater_local_target_reached"
EVENT_REST_STARTED = "meater_local_rest_started"
EVENT_REST_COMPLETE = "meater_local_rest_complete"
EVENT_COOK_STARTED = "meater_local_cook_started"
EVENT_COOK_STOPPED = "meater_local_cook_stopped"

# ─── Service names ────────────────────────────────────────────────
SERVICE_START_COOK = "start_cook"
SERVICE_STOP_COOK = "stop_cook"
SERVICE_SET_TARGET = "set_target_temperature"

# ─── Defaults ───────────────────────────────────────────────────
DEFAULT_TARGET_F = 130.0  # °F — medium-rare beef
DEFAULT_TARGET_C = 54.5   # °C
DEFAULT_AMBIENT_THRESHOLD_F = 300.0  # °F — clearly something is wrong
DEFAULT_AMBIENT_THRESHOLD_C = 150.0   # °C
DEFAULT_REST_MINUTES = 3
REST_MINUTES_MIN = 1
REST_MINUTES_MAX = 60

# ─── Sensor naming ───────────────────────────────────────────────
def sensor_name(probe_name: str) -> str:
    return f"sensor.meater_{probe_name.replace(' ', '_').lower()}"

def alarm_name(probe_name: str, alarm_type: str) -> str:
    return f"binary_sensor.meater_{probe_name.replace(' ', '_').lower()}_{alarm_type}"
