"""Sensors showing the latest enひかり電気 monthly statement."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import LOGIN_URL, MonthlyStatement
from .const import CURRENCY, DOMAIN, MANUFACTURER
from .coordinator import EnHikariDenkiConfigEntry, EnHikariDenkiCoordinator

# The coordinator does all the fetching.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class EnHikariDenkiSensorEntityDescription(SensorEntityDescription):
    """Describes an enひかり電気 sensor."""

    value_fn: Callable[[MonthlyStatement], float | date | None]


def _monetary(
    key: str, value_fn: Callable[[MonthlyStatement], float | None]
) -> EnHikariDenkiSensorEntityDescription:
    return EnHikariDenkiSensorEntityDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY,
        suggested_display_precision=0,
        value_fn=value_fn,
    )


SENSORS: tuple[EnHikariDenkiSensorEntityDescription, ...] = (
    EnHikariDenkiSensorEntityDescription(
        key="billing_month",
        translation_key="billing_month",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda statement: statement.month,
    ),
    EnHikariDenkiSensorEntityDescription(
        key="energy_usage",
        translation_key="energy_usage",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=lambda statement: statement.usage_kwh,
    ),
    _monetary("total_cost", lambda statement: statement.total),
    _monetary("basic_charge", lambda statement: statement.basic_charge),
    _monetary("energy_charge", lambda statement: statement.energy_charge),
    _monetary("renewable_levy", lambda statement: statement.renewable_levy),
    _monetary("discount", lambda statement: statement.discount),
    EnHikariDenkiSensorEntityDescription(
        key="renewable_levy_rate",
        translation_key="renewable_levy_rate",
        native_unit_of_measurement=f"{CURRENCY}/{UnitOfEnergy.KILO_WATT_HOUR}",
        suggested_display_precision=2,
        value_fn=lambda statement: statement.renewable_levy_rate,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnHikariDenkiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors from a config entry."""
    async_add_entities(
        EnHikariDenkiSensor(entry.runtime_data, description) for description in SENSORS
    )


class EnHikariDenkiSensor(CoordinatorEntity[EnHikariDenkiCoordinator], SensorEntity):
    """A value from the latest monthly statement."""

    _attr_has_entity_name = True
    entity_description: EnHikariDenkiSensorEntityDescription

    def __init__(
        self,
        coordinator: EnHikariDenkiCoordinator,
        description: EnHikariDenkiSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self.entity_description = description
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            manufacturer=MANUFACTURER,
            name=entry.title,
            configuration_url=LOGIN_URL,
        )

    @property
    @override
    def available(self) -> bool:
        """Return if a statement is available."""
        return super().available and self.coordinator.latest is not None

    @property
    @override
    def native_value(self) -> float | date | None:
        """Return the value from the latest statement."""
        if (statement := self.coordinator.latest) is None:
            return None
        return self.entity_description.value_fn(statement)
