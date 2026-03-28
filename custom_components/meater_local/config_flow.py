"""Config flow for Meater Local — picks ESPHome sensors for each probe."""

import asyncio
import re
from typing import Any, Optional

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    FlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_NAME, UnitOfTemperature
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.entity_registry import (
    async_entries_for_config_entry,
    async_get,
)

from .const import (
    CONF_AMBIENT_SENSOR,
    CONF_AMBIENT_THRESHOLD,
    CONF_BATTERY_SENSOR,
    CONF_PROBE_NAME,
    CONF_TARGET_TEMP,
    CONF_TEMP_UNIT,
    CONF_TIP_SENSOR,
    DEFAULT_AMBIENT_THRESHOLD_F,
    DEFAULT_TARGET_F,
    DOMAIN,
)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PROBE_NAME, default="Meater 1"): str,
        vol.Required(CONF_TIP_SENSOR): selector.EntitySelector(
            selector.EntitySelectorConfig(
                filter=selector.EntityFilterCriteria(
                    domain="sensor",
                    device_class="temperature",
                ),
                multiple=False,
            ),
        ),
        vol.Optional(CONF_AMBIENT_SENSOR): selector.EntitySelector(
            selector.EntitySelectorConfig(
                filter=selector.EntityFilterCriteria(
                    domain="sensor",
                    device_class="temperature",
                ),
                multiple=False,
            ),
        ),
        vol.Optional(CONF_BATTERY_SENSOR): selector.EntitySelector(
            selector.EntitySelectorConfig(
                filter=selector.EntityFilterCriteria(domain="sensor"),
                multiple=False,
            ),
        ),
        vol.Required(CONF_TARGET_TEMP, default=DEFAULT_TARGET_F): vol.Coerce(float),
        vol.Required(CONF_TEMP_UNIT, default="°F"): vol.In(["°F", "°C"]),
        vol.Optional(CONF_AMBIENT_THRESHOLD, default=DEFAULT_AMBIENT_THRESHOLD_F): vol.Coerce(float),
    }
)


class MeaterLocalConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow for Meater Local."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """First step: user fills in probe details."""
        errors: dict[str, str] = {}

        if user_input is not None:
            # Validate tip sensor is set
            if not user_input.get(CONF_TIP_SENSOR):
                errors[CONF_TIP_SENSOR] = "required"

            # Validate target temp is positive
            target: float = user_input.get(CONF_TARGET_TEMP, 0)
            if target <= 0:
                errors[CONF_TARGET_TEMP] = "invalid_target"

            if not errors:
                # Derive unit from the ESPHome sensor if possible
                temp_unit = user_input.get(CONF_TEMP_UNIT, "°F")

                # Normalize target temp to the selected unit
                # (ESPHome sends °C; we store in display unit)
                entry_data = {
                    CONF_PROBE_NAME: user_input[CONF_PROBE_NAME],
                    CONF_TIP_SENSOR: user_input[CONF_TIP_SENSOR],
                    CONF_AMBIENT_SENSOR: user_input.get(CONF_AMBIENT_SENSOR),
                    CONF_BATTERY_SENSOR: user_input.get(CONF_BATTERY_SENSOR),
                    CONF_TARGET_TEMP: target,
                    CONF_TEMP_UNIT: temp_unit,
                    CONF_AMBIENT_THRESHOLD: user_input.get(CONF_AMBIENT_THRESHOLD),
                }

                # Create a unique entry ID based on probe name
                name_slug = re.sub(r"[^a-z0-9]", "_", user_input[CONF_PROBE_NAME].lower())
                await self.async_set_unique_id(f"meater_local_{name_slug}")
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=f"Meater Local — {user_input[CONF_PROBE_NAME]}",
                    data=entry_data,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
            description_placeholders={
                "hint_tip": "Select the tip temperature sensor from your ESPHome Meater device "
                "(e.g. sensor.livingroomproxy_meater_tip_temperature)",
                "hint_ambient": "Select the ambient temperature sensor (optional, same ESPHome device)",
                "hint_battery": "Select the battery sensor (optional)",
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return MeaterLocalOptionsFlow(entry)


class MeaterLocalOptionsFlow(OptionsFlow):
    """Options flow — lets user change settings after initial setup."""

    def __init__(self, entry: ConfigEntry) -> None:
        self.entry = entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Show current config with editable fields."""
        if user_input is not None:
            # Update entry data with new values
            new_data = {**self.entry.data, **user_input}
            self.hass.config_entries.async_update_entry(self.entry, data=new_data)
            return self.async_create_entry(title="", data={})

        current = self.entry.data
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_PROBE_NAME,
                    default=current.get(CONF_PROBE_NAME, "Meater 1"),
                ): str,
                vol.Optional(
                    CONF_TARGET_TEMP,
                    default=current.get(CONF_TARGET_TEMP, DEFAULT_TARGET_F),
                ): vol.Coerce(float),
                vol.Optional(
                    CONF_TEMP_UNIT,
                    default=current.get(CONF_TEMP_UNIT, "°F"),
                ): vol.In(["°F", "°C"]),
                vol.Optional(
                    CONF_AMBIENT_THRESHOLD,
                    default=current.get(
                        CONF_AMBIENT_THRESHOLD, DEFAULT_AMBIENT_THRESHOLD_F
                    ),
                ): vol.Coerce(float),
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)
