"""Read-only binary sensor entities for Solar Battery Manager."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, VERSION
from .coordinator import SolarBatteryCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Solar Battery Manager binary sensors."""
    coordinator: SolarBatteryCoordinator = entry.runtime_data
    async_add_entities(
        [
            SolarBatteryReadyBinarySensor(coordinator, entry),
            InsufficientChargePowerBinarySensor(coordinator, entry),
        ]
    )


class SolarBatteryReadyBinarySensor(
    CoordinatorEntity[SolarBatteryCoordinator],
    BinarySensorEntity,
):
    """Indicates whether the target SOC calculation is valid and ready."""

    _attr_has_entity_name = True
    _attr_translation_key = "calculation_ready"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: SolarBatteryCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_ready"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Solar Battery Manager",
            manufacturer="Solar Battery Manager",
            model="Adaptive Night Charge Controller",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def is_on(self) -> bool | None:
        """Return True only when the effective calculation is valid."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.effective_result.is_valid


class InsufficientChargePowerBinarySensor(
    CoordinatorEntity[SolarBatteryCoordinator],
    BinarySensorEntity,
):
    """Indicates whether configured grid charge power cannot reach target SOC in time."""

    _attr_has_entity_name = True
    _attr_translation_key = "insufficient_charge_power"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: SolarBatteryCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_insufficient_charge_power"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Solar Battery Manager",
            manufacturer="Solar Battery Manager",
            model="Adaptive Night Charge Controller",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def is_on(self) -> bool | None:
        """Return True when a valid charge plan cannot reach target SOC in the window."""
        if self.coordinator.data is None:
            return None
        plan = self.coordinator.data.charge_plan
        if not plan.is_valid or plan.can_reach_target_in_window is None:
            return False
        return not plan.can_reach_target_in_window

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return charge power shortfall details."""
        if self.coordinator.data is None:
            return None
        plan = self.coordinator.data.charge_plan
        return {
            "charging_current_a": plan.charging_current_a,
            "charging_power_kw": (
                round(plan.charging_power_kw, 2) if plan.charging_power_kw is not None else None
            ),
            "estimated_duration_minutes": plan.estimated_duration_minutes,
            "window_duration_minutes": plan.window_duration_minutes,
            "max_reachable_soc_pct": plan.max_reachable_soc_pct,
            "warning_message": plan.warning_message,
        }
