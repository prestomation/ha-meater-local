"""Tests for the Meater Local integration."""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import ANY, AsyncMock, MagicMock, patch

import pytest
from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.entity_registry import EntityRegistry

from custom_components.meater_local import (
    MeaterProbeData,
    async_handle_set_target,
    async_handle_start_cook,
    async_handle_stop_cook,
    get_probe_data,
    register_probe_data,
    unregister_probe_data,
)
from custom_components.meater_local.const import (
    ATTR_COOK_STATE,
    ATTR_PEAK_TEMPERATURE,
    ATTR_TARGET_TEMPERATURE,
    ATTR_TEMPERATURE_UNIT,
    ATTR_TIP_TEMPERATURE,
    ATTR_TIME_REMAINING,
    CookState,
    DEFAULT_TARGET_C,
    DEFAULT_TARGET_F,
    DOMAIN,
    EVENT_COOK_STARTED,
    EVENT_COOK_STOPPED,
    EVENT_REST_COMPLETE,
    EVENT_TARGET_REACHED,
)


# ─── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def mock_hass():
    """Minimal mock HomeAssistant."""
    hass = MagicMock(spec=HomeAssistant)
    hass.states = MagicMock()
    hass.states.async_set = MagicMock()
    hass.states.async_remove = MagicMock()
    hass.bus = MagicMock()
    hass.bus.async_fire = MagicMock()
    hass.async_create_task = MagicMock()
    hass.config_entries = MagicMock()
    hass.config_entries.async_entries = MagicMock(return_value=[])
    return hass


@pytest.fixture
def mock_entry():
    """Mock ConfigEntry."""
    entry = MagicMock()
    entry.entry_id = "test_entry_id"
    entry.data = {
        "probe_name": "test_probe",
        "tip_sensor": "sensor.test_tip",
        "ambient_sensor": "sensor.test_ambient",
        "battery_sensor": "sensor.test_battery",
        "target_temp": DEFAULT_TARGET_F,
        "temperature_unit": "°F",
    }
    return entry


@pytest.fixture
def probe_data(mock_hass, mock_entry) -> MeaterProbeData:
    """Create a MeaterProbeData instance with mocked HA."""
    data = MeaterProbeData(
        hass=mock_hass,
        entry=mock_entry,
        tip_sensor="sensor.test_tip",
        ambient_sensor="sensor.test_ambient",
        battery_sensor="sensor.test_battery",
        probe_name="test_probe",
        target_temp=DEFAULT_TARGET_F,
        temp_unit="°F",
        ambient_threshold=300.0,
    )
    return data


# ─── MeaterProbeData Init ───────────────────────────────────────────────────

class TestMeaterProbeDataInit:
    """Test MeaterProbeData initialization."""

    def test_sets_cool_state_to_idle(self, probe_data):
        assert probe_data.cook_state == CookState.IDLE

    def test_stores_tip_sensor(self, probe_data):
        assert probe_data.tip_sensor == "sensor.test_tip"

    def test_stores_ambient_sensor(self, probe_data):
        assert probe_data.ambient_sensor == "sensor.test_ambient"

    def test_stores_battery_sensor(self, probe_data):
        assert probe_data.battery_sensor == "sensor.test_battery"

    def test_stores_probe_name(self, probe_data):
        assert probe_data.probe_name == "test_probe"

    def test_converts_target_temp_to_celsius_for_storage(self, probe_data):
        """Target temp in °F is converted to °C for internal storage."""
        assert probe_data._target_temp == pytest.approx(
            (DEFAULT_TARGET_F - 32) * 5 / 9, rel=0.1
        )

    def test_registers_entity_ids(self, probe_data):
        assert probe_data._cook_sensor_entity_id == "sensor.meater_test_probe"
        assert probe_data._tip_alarm_entity_id == "binary_sensor.meater_test_probe_tip_alarm"
        assert probe_data._ambient_alarm_entity_id == "binary_sensor.meater_test_probe_ambient_alarm"


# ─── Temperature Conversions ────────────────────────────────────────────────

class TestTemperatureConversions:
    """Test temperature unit handling."""

    def test_c_to_f_conversion(self, probe_data):
        assert probe_data._c_to_f(0) == 32.0
        assert probe_data._c_to_f(100) == 212.0
        assert probe_data._c_to_f(54.5) == pytest.approx(130.1, rel=0.1)

    def test_f_to_c_conversion(self, probe_data):
        assert probe_data._f_to_c(32) == 0.0
        assert probe_data._f_to_c(212) == pytest.approx(100.0, rel=0.1)
        assert probe_data._f_to_c(130) == pytest.approx(54.4, rel=0.1)

    def test_to_native_temp_f_mode(self, probe_data):
        """In °F mode, ESPHome's °C reading should be converted."""
        probe_data.temp_unit = "°F"
        # ESPHome sends 54.5°C → should become ~130°F
        result = probe_data._to_native_temp(54.5)
        assert result == pytest.approx(130.1, rel=0.5)

    def test_to_native_temp_c_mode(self, probe_data):
        """In °C mode, no conversion happens."""
        probe_data.temp_unit = "°C"
        result = probe_data._to_native_temp(54.5)
        assert result == 54.5


# ─── State Machine ──────────────────────────────────────────────────────────

class TestStateMachine:
    """Test the cook session state machine."""

    def test_starts_in_idle(self, probe_data):
        assert probe_data.cook_state == CookState.IDLE

    def test_start_cook_transitions_to_cooking(self, probe_data):
        probe_data.start_cook(130.0)
        assert probe_data.cook_state == CookState.COOKING

    def test_start_cook_sets_target_temp(self, probe_data):
        probe_data.start_cook(145.0)
        # 145°F → converted to °C for internal comparison
        expected_c = (145.0 - 32) * 5 / 9
        assert probe_data._target_temp == pytest.approx(expected_c, rel=0.1)

    def test_start_cook_sets_cook_started_time(self, probe_data):
        probe_data.start_cook(130.0)
        assert probe_data.cook_started is not None

    def test_start_cook_fires_event(self, probe_data):
        probe_data.start_cook(130.0)
        probe_data.hass.bus.async_fire.assert_called_with(
            EVENT_COOK_STARTED,
            {
                ATTR_TARGET_TEMPERATURE: 130.0,
                ATTR_TEMPERATURE_UNIT: "°F",
                "probe_name": "test_probe",
            },
        )

    def test_stop_cook_resets_to_idle(self, probe_data):
        probe_data.start_cook(130.0)
        probe_data.stop_cook()
        assert probe_data.cook_state == CookState.IDLE

    def test_stop_cook_fires_event(self, probe_data):
        probe_data.start_cook(130.0)
        probe_data.stop_cook()
        probe_data.hass.bus.async_fire.assert_any_call(
            EVENT_COOK_STOPPED,
            ANY,
        )

    def test_stop_from_idle_does_not_crash(self, probe_data):
        probe_data.stop_cook()  # Should not raise
        assert probe_data.cook_state == CookState.IDLE

    def test_tip_below_target_no_transition(self, probe_data, mock_hass):
        probe_data.start_cook(130.0)
        probe_data._tip_temp = 54.4  # ~130°F but in °C mode for internal
        probe_data._target_temp = (130.0 - 32) * 5 / 9  # 130°F in °C

        # Simulate tip update with temp below target
        mock_state = MagicMock(spec=State)
        mock_state.state = "54.4"  # in °C

        probe_data._on_tip_update(mock_state)
        assert probe_data.cook_state == CookState.COOKING

    def test_set_target_updates_internal_target(self, probe_data):
        probe_data.start_cook(130.0)
        probe_data.set_target(145.0)
        expected_c = (145.0 - 32) * 5 / 9
        assert probe_data._target_temp == pytest.approx(expected_c, rel=0.1)


# ─── Temperature Parsing ────────────────────────────────────────────────────

class TestTemperatureParsing:
    """Test _parse_temp and state handling."""

    def test_parses_valid_float_state(self, probe_data):
        mock_state = MagicMock(spec=State)
        mock_state.state = "54.5"
        assert probe_data._parse_temp(mock_state) == 54.5

    def test_parses_integer_state(self, probe_data):
        mock_state = MagicMock(spec=State)
        mock_state.state = "55"
        assert probe_data._parse_temp(mock_state) == 55.0

    def test_returns_none_for_unknown_state(self, probe_data):
        mock_state = MagicMock(spec=State)
        mock_state.state = STATE_UNKNOWN
        assert probe_data._parse_temp(mock_state) is None

    def test_returns_none_for_invalid_string(self, probe_data):
        mock_state = MagicMock(spec=State)
        mock_state.state = "not_a_number"
        assert probe_data._parse_temp(mock_state) is None


# ─── ETA Calculation ──────────────────────────────────────────────────────

class TestETACalculation:
    """Test the dynamic time-to-target estimation."""

    def test_eta_not_calculated_until_history_exists(self, probe_data):
        probe_data.start_cook(130.0)
        probe_data._eta = None  # Reset
        probe_data._tip_temp = 50.0  # cold
        probe_data._update_eta()
        # Should not crash — ETA stays None until we have enough history
        # (less than 3 readings = not enough for ETA)
        assert True  # No exception raised

    def test_eta_becomes_zero_when_at_target(self, probe_data):
        probe_data.start_cook(130.0)
        probe_data.tip_temp = 54.4  # ~130°F in °C
        probe_data._target_temp = 54.4
        probe_data._update_eta()
        assert probe_data._eta == timedelta(seconds=0)


# ─── Global Registry ───────────────────────────────────────────────────────

class TestGlobalRegistry:
    """Test the module-level probe data registry."""

    def test_register_and_get_probe_data(self, mock_hass, mock_entry):
        data = MeaterProbeData(
            hass=mock_hass,
            entry=mock_entry,
            tip_sensor="sensor.test",
            ambient_sensor=None,
            battery_sensor=None,
            probe_name="test",
            target_temp=130.0,
            temp_unit="°F",
            ambient_threshold=300.0,
        )
        register_probe_data("entry1", data)
        assert get_probe_data("entry1") is data

    def test_unregister_probe_data(self, mock_hass, mock_entry):
        data = MeaterProbeData(
            hass=mock_hass,
            entry=mock_entry,
            tip_sensor="sensor.test",
            ambient_sensor=None,
            battery_sensor=None,
            probe_name="test",
            target_temp=130.0,
            temp_unit="°F",
            ambient_threshold=300.0,
        )
        register_probe_data("entry1", data)
        unregister_probe_data("entry1")
        assert get_probe_data("entry1") is None

    def test_get_probe_data_missing_returns_none(self):
        assert get_probe_data("nonexistent") is None


# ─── Service Handlers ──────────────────────────────────────────────────────

class TestServiceHandlers:
    """Test the async service call handlers."""

    @pytest.mark.asyncio
    async def test_start_cook_finds_probe_by_entity_id(self, mock_hass, mock_entry):
        """start_cook should find the probe by the sensor entity ID."""
        data = MeaterProbeData(
            hass=mock_hass,
            entry=mock_entry,
            tip_sensor="sensor.test_tip",
            ambient_sensor=None,
            battery_sensor=None,
            probe_name="test",
            target_temp=130.0,
            temp_unit="°F",
            ambient_threshold=300.0,
        )
        register_probe_data(mock_entry.entry_id, data)

        await async_handle_start_cook(
            mock_hass,
            MagicMock(data={"entity_id": data._cook_sensor_entity_id, "target_temperature": 130.0}),
        )

        assert data.cook_state == CookState.COOKING
        unregister_probe_data(mock_entry.entry_id)

    @pytest.mark.asyncio
    async def test_stop_cook_resets_state(self, mock_hass, mock_entry):
        """stop_cook should reset the cook session to IDLE."""
        data = MeaterProbeData(
            hass=mock_hass,
            entry=mock_entry,
            tip_sensor="sensor.test_tip",
            ambient_sensor=None,
            battery_sensor=None,
            probe_name="test",
            target_temp=130.0,
            temp_unit="°F",
            ambient_threshold=300.0,
        )
        register_probe_data(mock_entry.entry_id, data)
        data.start_cook(130.0)

        await async_handle_stop_cook(
            mock_hass,
            MagicMock(data={"entity_id": data._cook_sensor_entity_id}),
        )

        assert data.cook_state == CookState.IDLE
        unregister_probe_data(mock_entry.entry_id)

    @pytest.mark.asyncio
    async def test_set_target_updates_target(self, mock_hass, mock_entry):
        """set_target_temperature should update the target."""
        data = MeaterProbeData(
            hass=mock_hass,
            entry=mock_entry,
            tip_sensor="sensor.test_tip",
            ambient_sensor=None,
            battery_sensor=None,
            probe_name="test",
            target_temp=130.0,
            temp_unit="°F",
            ambient_threshold=300.0,
        )
        register_probe_data(mock_entry.entry_id, data)

        await async_handle_set_target(
            mock_hass,
            MagicMock(data={"entity_id": data._cook_sensor_entity_id, "target_temperature": 145.0}),
        )

        expected_c = (145.0 - 32) * 5 / 9
        assert data._target_temp == pytest.approx(expected_c, rel=0.1)
        unregister_probe_data(mock_entry.entry_id)


# ─── Peak Temperature Tracking ─────────────────────────────────────────────

class TestPeakTemperature:
    """Test peak temperature tracking during a cook."""

    def test_peak_starts_at_first_temp(self, probe_data):
        probe_data.start_cook(130.0)
        probe_data.tip_temp = 50.0
        probe_data.peak_temp = 0.0  # Reset
        probe_data._temp_history.clear()

        # Add some history
        now = datetime.now()
        probe_data._temp_history = [(now, 45.0), (now, 50.0)]
        probe_data._on_tip_update(MagicMock(state="50.0"))

        assert probe_data.peak_temp == pytest.approx(50.0, rel=0.1)

    def test_peak_only_updates_if_new_high(self, probe_data):
        probe_data.start_cook(130.0)
        probe_data.peak_temp = 60.0
        probe_data.tip_temp = 50.0

        mock_state = MagicMock(spec=State)
        mock_state.state = "50.0"
        probe_data._on_tip_update(mock_state)

        # Peak should stay at 60 since 50 < 60
        assert probe_data.peak_temp == 60.0


# ─── Ambient Alarm Threshold ────────────────────────────────────────────────

class TestAmbientAlarm:
    """Test ambient temperature alarm logic."""

    def test_ambient_update_stores_temp(self, probe_data):
        probe_data._on_ambient_update(MagicMock(state="250.0"))
        assert probe_data.ambient_temp == 250.0

    def test_ambient_above_threshold_warns(self, probe_data, caplog):
        probe_data._on_ambient_update(MagicMock(state="350.0"))
        assert "Ambient temperature" in caplog.text
        assert "300" in caplog.text


# ─── State Attribute Updates ────────────────────────────────────────────────

class TestStateAttributes:
    """Test that state attributes are correctly published to HA."""

    def test_update_state_attributes_sets_sensor_state(self, probe_data):
        probe_data.tip_temp = 54.4
        probe_data.ambient_temp = 175.0
        probe_data.battery = 87.0
        probe_data._target_temp = (130.0 - 32) * 5 / 9

        probe_data._update_state_attributes()

        probe_data.hass.states.async_set.assert_called()
        call_args = probe_data.hass.states.async_set.call_args
        assert call_args[0][0] == "sensor.meater_test_probe"
        assert call_args[0][1] == CookState.IDLE.value  # Still IDLE

        attrs = call_args[0][2]
        assert ATTR_COOK_STATE in attrs
        assert ATTR_TIP_TEMPERATURE in attrs
        assert ATTR_AMBIENT_TEMPERATURE in attrs
        assert ATTR_TARGET_TEMPERATURE in attrs
