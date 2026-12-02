"""Definition for Duplicati backup software sensors."""

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.components.sensor.const import SensorDeviceClass, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_URL,
    PERCENTAGE,
    EntityCategory,
    UnitOfInformation,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    MANUFACTURER,
    METRIC_CURRENT_DETAILS,
    METRIC_CURRENT_FILE,
    METRIC_CURRENT_PHASE,
    METRIC_CURRENT_PROCESSED_FILES,
    METRIC_CURRENT_PROCESSED_SIZE,
    METRIC_CURRENT_PROGRESS,
    METRIC_CURRENT_TOTAL_FILES,
    METRIC_CURRENT_TOTAL_SIZE,
    METRIC_LAST_DURATION,
    METRIC_LAST_ERROR_MESSAGE,
    METRIC_LAST_EXECUTION,
    METRIC_LAST_SOURCE_FILES,
    METRIC_LAST_SOURCE_SIZE,
    METRIC_LAST_TARGET_FILES,
    METRIC_LAST_TARGET_SIZE,
    METRIC_NEXT_EXECUTION,
    MODEL,
)

SENSORS = {
    METRIC_NEXT_EXECUTION: SensorEntityDescription(
        key=METRIC_NEXT_EXECUTION,
        icon="mdi:calendar-arrow-right",
        device_class=SensorDeviceClass.TIMESTAMP,
        state_class=None,
        native_unit_of_measurement=None,
        translation_key=METRIC_NEXT_EXECUTION,
    ),
    METRIC_LAST_EXECUTION: SensorEntityDescription(
        key=METRIC_LAST_EXECUTION,
        icon="mdi:calendar-arrow-left",
        device_class=SensorDeviceClass.TIMESTAMP,
        state_class=None,
        native_unit_of_measurement=None,
        translation_key=METRIC_LAST_EXECUTION,
    ),
    METRIC_LAST_DURATION: SensorEntityDescription(
        key=METRIC_LAST_DURATION,
        icon="mdi:timer-outline",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_display_precision=1,
        translation_key=METRIC_LAST_DURATION,
    ),
    METRIC_LAST_SOURCE_FILES: SensorEntityDescription(
        key=METRIC_LAST_SOURCE_FILES,
        icon="mdi:file-multiple",
        device_class=None,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=None,
        translation_key=METRIC_LAST_SOURCE_FILES,
    ),
    METRIC_LAST_SOURCE_SIZE: SensorEntityDescription(
        key=METRIC_LAST_SOURCE_SIZE,
        icon="mdi:memory",
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.MEGABYTES,
        suggested_display_precision=2,
        translation_key=METRIC_LAST_SOURCE_SIZE,
    ),
    METRIC_LAST_TARGET_SIZE: SensorEntityDescription(
        key=METRIC_LAST_TARGET_SIZE,
        icon="mdi:memory",
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.MEGABYTES,
        suggested_display_precision=2,
        translation_key=METRIC_LAST_TARGET_SIZE,
    ),
    METRIC_LAST_TARGET_FILES: SensorEntityDescription(
        key=METRIC_LAST_TARGET_FILES,
        icon="mdi:file-multiple",
        device_class=None,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=None,
        translation_key=METRIC_LAST_TARGET_FILES,
    ),
    METRIC_LAST_ERROR_MESSAGE: SensorEntityDescription(
        key=METRIC_LAST_ERROR_MESSAGE,
        icon="mdi:alert-circle-outline",
        device_class=None,
        state_class=None,
        native_unit_of_measurement=None,
        translation_key=METRIC_LAST_ERROR_MESSAGE,
    ),
    # Live progress of a running backup
    METRIC_CURRENT_PHASE: SensorEntityDescription(
        key=METRIC_CURRENT_PHASE,
        icon="mdi:progress-clock",
        translation_key=METRIC_CURRENT_PHASE,
    ),
    METRIC_CURRENT_PROGRESS: SensorEntityDescription(
        key=METRIC_CURRENT_PROGRESS,
        icon="mdi:progress-upload",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        translation_key=METRIC_CURRENT_PROGRESS,
    ),
    METRIC_CURRENT_PROCESSED_FILES: SensorEntityDescription(
        key=METRIC_CURRENT_PROCESSED_FILES,
        icon="mdi:file-check-outline",
        state_class=SensorStateClass.MEASUREMENT,
        translation_key=METRIC_CURRENT_PROCESSED_FILES,
    ),
    METRIC_CURRENT_TOTAL_FILES: SensorEntityDescription(
        key=METRIC_CURRENT_TOTAL_FILES,
        icon="mdi:file-multiple-outline",
        state_class=SensorStateClass.MEASUREMENT,
        translation_key=METRIC_CURRENT_TOTAL_FILES,
    ),
    METRIC_CURRENT_PROCESSED_SIZE: SensorEntityDescription(
        key=METRIC_CURRENT_PROCESSED_SIZE,
        icon="mdi:database-check-outline",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.MEGABYTES,
        suggested_display_precision=2,
        translation_key=METRIC_CURRENT_PROCESSED_SIZE,
    ),
    METRIC_CURRENT_TOTAL_SIZE: SensorEntityDescription(
        key=METRIC_CURRENT_TOTAL_SIZE,
        icon="mdi:database-outline",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.MEGABYTES,
        suggested_display_precision=2,
        translation_key=METRIC_CURRENT_TOTAL_SIZE,
    ),
    # Changes every few seconds with long values: disabled by default
    METRIC_CURRENT_FILE: SensorEntityDescription(
        key=METRIC_CURRENT_FILE,
        icon="mdi:file-arrow-up-down-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        translation_key=METRIC_CURRENT_FILE,
    ),
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Duplicati sensors based on a config entry."""
    backups: dict[str, str] = hass.data[DOMAIN][entry.entry_id]["backups"]
    coordinators = hass.data[DOMAIN][entry.entry_id]["coordinators"]
    for backup_id, backup_name in backups.items():
        coordinator = coordinators[backup_id]
        backup = {"id": backup_id, "name": backup_name}
        sensors = create_sensors(hass, entry, backup, coordinator)
        # Add sensors to hass
        async_add_entities(sensors)


def create_sensors(
    hass: HomeAssistant, entry: ConfigEntry, backup, coordinator
) -> list[Any]:
    """Create sensor entities for the given resource."""
    sensors = []
    host = hass.data[DOMAIN][entry.entry_id]["host"]
    version_info = hass.data[DOMAIN][entry.entry_id]["version_info"]
    url = entry.data[CONF_URL]
    unique_id = f"{host}/{backup['id']}"

    device_info = DeviceInfo(
        name=f"{backup['name']} Backup",
        model=MODEL,
        manufacturer=MANUFACTURER,
        configuration_url=url,
        sw_version=version_info.get("server_version"),
        serial_number=unique_id,
        identifiers={(DOMAIN, unique_id)},
        entry_type=DeviceEntryType.SERVICE,
    )

    for description in SENSORS.values():
        sensor_class = (
            DuplicatiPhaseSensor
            if description.key == METRIC_CURRENT_PHASE
            else DuplicatiSensor
        )
        sensor = sensor_class(coordinator, description, device_info)
        sensors.append(sensor)
    return sensors


class DuplicatiSensor(CoordinatorEntity, SensorEntity):
    """Representation of a Duplicati sensor."""

    _attr_has_entity_name = True
    entity_description: SensorEntityDescription
    device_info: DeviceInfo

    def __init__(
        self,
        coordinator,
        description: SensorEntityDescription,
        device_info: DeviceInfo,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self.device_info = device_info
        self._attr_unique_id = f"{device_info.get('serial_number')}-{description.key}"

    @property
    def translation_key(self) -> str | None:
        """Return the translation key to translate the entity's name and states."""
        return self.entity_description.translation_key

    @property
    def unique_id(self) -> str | None:
        """Return the unique ID."""
        return self._attr_unique_id

    @property
    def native_value(self) -> StateType:
        """Return the state of the sensor."""
        if self.coordinator.data is None:
            return None
        value = self.coordinator.data.get(self.entity_description.key)
        if value is None:
            return None
        return value


class DuplicatiPhaseSensor(DuplicatiSensor):
    """Sensor for the current backup phase, with the raw progress as attributes."""

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the raw progress details of the running backup."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get(METRIC_CURRENT_DETAILS) or None
