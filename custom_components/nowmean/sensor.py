"""Sensors from the frame's advertisement."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, SIGNAL_STRENGTH_DECIBELS_MILLIWATT, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import NowMeanConfigEntry
from .coordinator import NowMeanCoordinator
from .entity import NowMeanEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class NowMeanSensorEntityDescription(SensorEntityDescription):
    """Describes a NowMean sensor."""

    value_fn: Callable[[NowMeanCoordinator], int | None]


SENSORS: tuple[NowMeanSensorEntityDescription, ...] = (
    NowMeanSensorEntityDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: c.info.battery if c.info else None,
    ),
    NowMeanSensorEntityDescription(
        key="rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda c: c.rssi,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: NowMeanConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(NowMeanSensor(coordinator, d) for d in SENSORS)


class NowMeanSensor(NowMeanEntity, SensorEntity):
    """A value from the advertisement."""

    entity_description: NowMeanSensorEntityDescription

    @property
    def native_value(self) -> int | None:
        """Return the value."""
        return self.entity_description.value_fn(self.coordinator)
