"""Meater Local — HA integration entry point."""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, OptionsFlow
from homeassistant.const import (
    ATTR_DEVICE_ID,
    ATTR_ENTITY_ID,
    CONF_NAME,
    EVENT_HOMEASSISTANT_STOP,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    HomeAssistant,
    ServiceCall,
    State,
    callback,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_state_change
from homeassistant.helpers.typing import ConfigType

from .const import (
    ATTR_AMBIENT_TEMPERATURE,
    ATTR_BATTERY,
    ATTR_COOK_STATE,
    ATTR_PEAK_TEMPERATURE,
    ATTR_REST_TIME_REMAINING,
    ATTR_TARGET_TEMPERATURE,
    ATTR_TIP_TEMPERATURE,
    ATTR_TIME_COOKING,
    ATTR_TIME_REMAINING,
    ATTR_TEMPERATURE_UNIT,
    CONF_AMBIENT_SENSOR,
    CONF_AMBIENT_THRESHOLD,
    CONF_BATTERY_SENSOR,
    CONF_PROBE_NAME,
    CONF_TARGET_TEMP,
    CONF_TEMP_UNIT,
    CONF_TIP_SENSOR,
    CookState,
    DEFAULT_AMBIENT_THRESHOLD_C,
    DEFAULT_AMBIENT_THRESHOLD_F,
    DEFAULT_REST_MINUTES,
    DEFAULT_TARGET_C,
    DEFAULT_TARGET_F,
    DOMAIN,
    EVENT_COOK_STARTED,
    EVENT_COOK_STOPPED,
    EVENT_REST_COMPLETE,
    EVENT_REST_STARTED,
    EVENT_TARGET_REACHED,
    PLATFORMS,
    SERVICE_SET_TARGET,
    SERVICE_START_COOK,
    SERVICE_STOP_COOK,
)

_LOGGER = logging.getLogger(__name__)

# ─── Service schemas ─────────────────────────────────────────────

START_COOK_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENTITY_ID): cv.entity_id,
        vol.Required(ATTR_TARGET_TEMPERATURE): vol.Coerce(float),
        vol.Optional(ATTR_TEMPERATURE_UNIT): vol.In(["°F", "°C", "F", "C"]),
    }
)

SET_TARGET_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENTITY_ID): cv.entity_id,
        vol.Required(ATTR_TARGET_TEMPERATURE): vol.Coerce(float),
    }
)

STOP_COOK_SCHEMA = vol.Schema({vol.Required(ATTR_ENTITY_ID): cv.entity_id})


# ─── MeaterProbeData ──────────────────────────────────────────────

class MeaterProbeData:
    """Holds all state for one Meater probe config entry."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        tip_sensor: str,
        ambient_sensor: Optional[str],
        battery_sensor: Optional[str],
        probe_name: str,
        target_temp: float,
        temp_unit: str,
        ambient_threshold: Optional[float],
    ):
        self.hass = hass
        self.entry = entry
        self.tip_sensor = tip_sensor
        self.ambient_sensor = ambient_sensor
        self.battery_sensor = battery_sensor
        self.probe_name = probe_name
        self._target_temp = target_temp
        self.temp_unit = temp_unit
        self.ambient_threshold = ambient_threshold or (
            DEFAULT_AMBIENT_THRESHOLD_F if temp_unit == "°F" else DEFAULT_AMBIENT_THRESHOLD_C
        )

        # ── Cook session state ────────────────────────────────────
        self.cook_state: CookState = CookState.IDLE
        self.tip_temp: Optional[float] = None
        self.ambient_temp: Optional[float] = None
        self.battery: Optional[float] = None
        self.peak_temp: float = 0.0
        self.cook_started: Optional[datetime] = None
        self.rest_started: Optional[datetime] = None
        self.rest_duration: timedelta = timedelta(minutes=DEFAULT_REST_MINUTES)

        # ── Temp rise tracking for ETA ─────────────────────────────
        self._temp_history: list[tuple[datetime, float]] = []
        self._eta: Optional[timedelta] = None

        # ── HA state tracking ─────────────────────────────────────
        self._unsub_tip: Optional[CALLBACK_TYPE] = None
        self._unsub_ambient: Optional[CALLBACK_TYPE] = None
        self._unsub_battery: Optional[CALLBACK_TYPE] = None

        # ── Entity IDs we create ─────────────────────────────────
        self._cook_sensor_entity_id: str = f"sensor.meater_{probe_name.replace(' ', '_').lower()}"
        self._tip_alarm_entity_id: str = f"binary_sensor.meater_{probe_name.replace(' ', '_').lower()}_tip_alarm"
        self._ambient_alarm_entity_id: str = f"binary_sensor.meater_{probe_name.replace(' ', '_').lower()}_ambient_alarm"

    # ── Temperature helpers ──────────────────────────────────────

    def _c_to_f(self, c: float) -> float:
        return c * 9 / 5 + 32

    def _f_to_c(self, f: float) -> float:
        return (f - 32) * 5 / 9

    def _to_native_temp(self, raw: float) -> float:
        """Ensure temperature is in the unit used by this probe."""
        # ESPHome sends °C; convert to display unit if user wants °F
        if self.temp_unit == "°F":
            return round(self._c_to_f(raw), 1)
        return round(raw, 1)

    def _parse_temp(self, state: State) -> Optional[float]:
        try:
            val = float(state.state)
            if val == 0 and "unknown" in state.state:
                return None
            return val
        except (ValueError, TypeError):
            return None

    # ── ETA calculation ─────────────────────────────────────────

    def _update_eta(self) -> None:
        """Estimate time to reach target based on temperature rise rate."""
        if self.tip_temp is None or self._target_temp is None:
            self._eta = None
            return

        diff = abs(self._target_temp - self.tip_temp)
        if diff < 1.0:
            self._eta = timedelta(seconds=0)
            return

        # Build temp history (last 10 readings, ~5 minutes)
        now = datetime.now()
        self._temp_history.append((now, self.tip_temp))
        self._temp_history = [
            (t, v) for t, v in self._temp_history if (now - t).total_seconds() < 600
        ]

        if len(self._temp_history) < 3:
            self._eta = None
            return

        oldest, oldest_val = self._temp_history[0]
        newest, newest_val = self._temp_history[-1]
        elapsed = (newest - oldest).total_seconds()
        if elapsed < 30:
            self._eta = None
            return

        rise_per_sec = (newest_val - oldest_val) / elapsed
        if abs(rise_per_sec) < 0.001:
            self._eta = None
            return

        remaining = abs(self._target_temp - self.tip_temp)
        sec_to_target = remaining / abs(rise_per_sec)
        self._eta = timedelta(seconds=round(sec_to_target))

    # ── State machine ───────────────────────────────────────────

    def _transition_to(self, new_state: CookState) -> None:
        if self.cook_state == new_state:
            return
        _LOGGER.debug(
            "[%s] Cook state: %s → %s", self.probe_name, self.cook_state.value, new_state.value
        )
        self.cook_state = new_state

    def _on_tip_update(self, state: State) -> None:
        """Called whenever the ESPHome tip temperature sensor changes."""
        raw = self._parse_temp(state)
        if raw is None:
            return

        self.tip_temp = self._to_native_temp(raw)

        if self.cook_state == CookState.IDLE:
            return

        # Track peak temperature
        if self.tip_temp > self.peak_temp:
            self.peak_temp = self.tip_temp

        # Update ETA
        self._update_eta()

        # Check target reached
        if (
            self.cook_state == CookState.COOKING
            and self._target_temp is not None
            and self.tip_temp >= self._target_temp
        ):
            self._transition_to(CookState.RESTING)
            self.rest_started = datetime.now()
            self._fire_event(
                EVENT_TARGET_REACHED,
                {
                    ATTR_TARGET_TEMPERATURE: self._target_temp,
                    ATTR_TIP_TEMPERATURE: self.tip_temp,
                    ATTR_PEAK_TEMPERATURE: self.peak_temp,
                    CONF_PROBE_NAME: self.probe_name,
                },
            )
            self.hass.async_create_task(self._run_rest_timer())

        self._update_state_attributes()

    def _on_ambient_update(self, state: State) -> None:
        """Called whenever the ambient temperature sensor changes."""
        raw = self._parse_temp(state)
        if raw is None:
            return
        self.ambient_temp = self._to_native_temp(raw)

        # Check ambient alarm threshold
        if self.ambient_temp > self.ambient_threshold:
            _LOGGER.warning(
                "[%s] Ambient temperature %.1f%s exceeds threshold %.1f%s",
                self.probe_name,
                self.ambient_temp,
                self.temp_unit,
                self.ambient_threshold,
                self.temp_unit,
            )

        self._update_state_attributes()

    def _on_battery_update(self, state: State) -> None:
        """Called when battery sensor updates."""
        try:
            self.battery = float(state.state)
        except (ValueError, TypeError):
            pass

    async def _run_rest_timer(self) -> None:
        """Wait for rest duration then transition to DONE."""
        await asyncio.sleep(self.rest_duration.total_seconds())
        if self.cook_state == CookState.RESTING:
            self._transition_to(CookState.DONE)
            self._fire_event(
                EVENT_REST_COMPLETE,
                {
                    ATTR_PEAK_TEMPERATURE: self.peak_temp,
                    CONF_PROBE_NAME: self.probe_name,
                },
            )
            self._update_state_attributes()

    def _update_state_attributes(self) -> None:
        """Push updated attributes to the cook sensor entity."""
        attrs = {
            ATTR_COOK_STATE: self.cook_state.value,
            ATTR_TIP_TEMPERATURE: self.tip_temp,
            ATTR_AMBIENT_TEMPERATURE: self.ambient_temp,
            ATTR_TARGET_TEMPERATURE: self._target_temp,
            ATTR_TEMPERATURE_UNIT: self.temp_unit,
            ATTR_PEAK_TEMPERATURE: self.peak_temp,
            ATTR_BATTERY: self.battery,
            ATTR_TIME_COOKING: (
                (datetime.now() - self.cook_started).total_seconds()
                if self.cook_started
                else 0
            ),
            ATTR_TIME_REMAINING: (
                int(self._eta.total_seconds()) if self._eta else None
            ),
            ATTR_REST_TIME_REMAINING: (
                int((self.rest_started + self.rest_duration - datetime.now()).total_seconds())
                if self.rest_started
                else None
            ),
        }
        self.hass.states.async_set(
            self._cook_sensor_entity_id, self.cook_state.value, attrs
        )

    def _fire_event(self, event_type: str, data: dict) -> None:
        self.hass.bus.async_fire(event_type, {**data, "entity_id": self._cook_sensor_entity_id})

    # ── Public control methods ───────────────────────────────────

    def start_cook(self, target_temp: float) -> None:
        """Begin a cooking session."""
        if self.temp_unit == "°F":
            # User gave °F, convert to °C for comparison against ESPHome's °C data
            self._target_temp = self._f_to_c(target_temp)
        else:
            self._target_temp = target_temp

        self.cook_state = CookState.COOKING
        self.peak_temp = self.tip_temp or 0.0
        self.cook_started = datetime.now()
        self.rest_started = None
        self._temp_history.clear()
        self._eta = None

        self._fire_event(
            EVENT_COOK_STARTED,
            {
                ATTR_TARGET_TEMPERATURE: target_temp,
                ATTR_TEMPERATURE_UNIT: self.temp_unit,
                CONF_PROBE_NAME: self.probe_name,
            },
        )
        self._update_state_attributes()

    def stop_cook(self) -> None:
        """Stop the current cooking session."""
        if self.cook_state != CookState.IDLE:
            self._fire_event(
                EVENT_COOK_STOPPED,
                {
                    ATTR_PEAK_TEMPERATURE: self.peak_temp,
                    ATTR_COOK_STATE: self.cook_state.value,
                    CONF_PROBE_NAME: self.probe_name,
                },
            )
        self.cook_state = CookState.IDLE
        self._target_temp = (
            DEFAULT_TARGET_F if self.temp_unit == "°F" else DEFAULT_TARGET_C
        )
        self.cook_started = None
        self.rest_started = None
        self._temp_history.clear()
        self._eta = None
        self._update_state_attributes()

    def set_target(self, target_temp: float) -> None:
        """Update the target temperature mid-cook."""
        if self.temp_unit == "°F":
            self._target_temp = self._f_to_c(target_temp)
        else:
            self._target_temp = target_temp
        self._update_state_attributes()

    # ── Lifecycle ───────────────────────────────────────────────

    async def start(self) -> None:
        """Start listening to ESPHome sensor state changes."""
        self._unsub_tip = async_track_state_change(
            self.hass,
            self.tip_sensor,
            self._on_tip_update,
        )
        if self.ambient_sensor:
            self._unsub_ambient = async_track_state_change(
                self.hass,
                self.ambient_sensor,
                self._on_ambient_update,
            )
        if self.battery_sensor:
            self._unsub_battery = async_track_state_change(
                self.hass,
                self.battery_sensor,
                self._on_battery_update,
            )

        # Initialize sensor state
        self._update_state_attributes()

    def stop(self) -> None:
        """Stop listening and clean up."""
        for unsub in [self._unsub_tip, self._unsub_ambient, self._unsub_battery]:
            if unsub:
                unsub()
        # Remove entities we created
        for eid in [
            self._cook_sensor_entity_id,
            self._tip_alarm_entity_id,
            self._ambient_alarm_entity_id,
        ]:
            self.hass.states.async_remove(eid)


# ─── Global data registry ─────────────────────────────────────────

_probe_data: dict[str, MeaterProbeData] = {}


def get_probe_data(entry_id: str) -> Optional[MeaterProbeData]:
    return _probe_data.get(entry_id)


def register_probe_data(entry_id: str, data: MeaterProbeData) -> None:
    _probe_data[entry_id] = data


def unregister_probe_data(entry_id: str) -> None:
    _probe_data.pop(entry_id, None)


# ─── Service handlers ────────────────────────────────────────────

async def async_handle_start_cook(hass: HomeAssistant, call: ServiceCall) -> None:
    target: float = call.data[ATTR_TARGET_TEMPERATURE]
    entity_id: str = call.data[ATTR_ENTITY_ID]

    entry_id = entity_id.replace("sensor.meater_", "").replace("sensor.meater_", "")
    for eid, data in _probe_data.items():
        if entity_id in (data._cook_sensor_entity_id, eid):
            data.start_cook(target)
            return
    _LOGGER.warning("start_cook: could not find probe for entity_id %s", entity_id)


async def async_handle_stop_cook(hass: HomeAssistant, call: ServiceCall) -> None:
    entity_id: str = call.data[ATTR_ENTITY_ID]
    for data in _probe_data.values():
        if entity_id in (data._cook_sensor_entity_id, entity_id):
            data.stop_cook()
            return


async def async_handle_set_target(hass: HomeAssistant, call: ServiceCall) -> None:
    target: float = call.data[ATTR_TARGET_TEMPERATURE]
    entity_id: str = call.data[ATTR_ENTITY_ID]
    for data in _probe_data.values():
        if entity_id in (data._cook_sensor_entity_id, entity_id):
            data.set_target(target)
            return


# ─── Config entry setup ──────────────────────────────────────────

async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up services (no config entry needed for services)."""
    hass.services.async_register(
        DOMAIN, SERVICE_START_COOK, async_handle_start_cook, START_COOK_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_STOP_COOK, async_handle_stop_cook, STOP_COOK_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_TARGET, async_handle_set_target, SET_TARGET_SCHEMA
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a Meater probe config entry."""
    probe_data = MeaterProbeData(
        hass=hass,
        entry=entry,
        tip_sensor=entry.data[CONF_TIP_SENSOR],
        ambient_sensor=entry.data.get(CONF_AMBIENT_SENSOR),
        battery_sensor=entry.data.get(CONF_BATTERY_SENSOR),
        probe_name=entry.data[CONF_PROBE_NAME],
        target_temp=entry.data.get(CONF_TARGET_TEMP, DEFAULT_TARGET_F),
        temp_unit=entry.data.get(CONF_TEMP_UNIT, "°F"),
        ambient_threshold=entry.data.get(CONF_AMBIENT_THRESHOLD),
    )

    register_probe_data(entry.entry_id, probe_data)

    # Create the cook sensor entity (we manage it directly via states API)
    hass.states.async_set(
        probe_data._cook_sensor_entity_id,
        CookState.IDLE.value,
        {
            ATTR_COOK_STATE: CookState.IDLE.value,
            ATTR_TIP_TEMPERATURE: None,
            ATTR_AMBIENT_TEMPERATURE: None,
            ATTR_TARGET_TEMPERATURE: probe_data._target_temp,
            ATTR_TEMPERATURE_UNIT: probe_data.temp_unit,
            ATTR_PEAK_TEMPERATURE: None,
            ATTR_BATTERY: None,
            ATTR_TIME_COOKING: 0,
            ATTR_TIME_REMAINING: None,
            ATTR_REST_TIME_REMAINING: None,
        },
    )

    # Create alarm binary sensors
    for alarm_eid, alarm_name_str, device_class in [
        (probe_data._tip_alarm_entity_id, f"{probe_data.probe_name} Tip Alarm", "heat"),
        (probe_data._ambient_alarm_entity_id, f"{probe_data.probe_name} Ambient Alarm", "heat"),
    ]:
        hass.states.async_set(alarm_eid, "off", {"friendly_name": alarm_name_str, "device_class": device_class})

    await probe_data.start()

    entry.async_on_unload(probe_data.stop)
    entry.async_on_unload(lambda: unregister_probe_data(entry.entry_id))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Remove a config entry."""
    data = get_probe_data(entry.entry_id)
    if data:
        data.stop()
        unregister_probe_data(entry.entry_id)
    return True
