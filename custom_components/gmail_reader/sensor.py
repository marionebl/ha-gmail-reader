"""Sensors for Gmail Reader."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import GmailReaderConfigEntry, GmailReaderCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GmailReaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    async_add_entities([LastMailSensor(coordinator), MatchedTodaySensor(coordinator)])


class _Base(CoordinatorEntity[GmailReaderCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: GmailReaderCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=coordinator.account,
        )


class LastMailSensor(_Base):
    """Timestamp of the newest matched mail."""

    _attr_translation_key = "last_mail"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: GmailReaderCoordinator) -> None:
        super().__init__(coordinator, "last_mail")

    @property
    def native_value(self) -> datetime | None:
        last = self.coordinator.data["last"]
        if not last:
            return None
        return dt_util.utc_from_timestamp(last["internal_date_ms"] / 1000)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        last = self.coordinator.data["last"]
        if not last:
            return None
        return {"sender": last["sender"], "subject": last["subject"]}


class MatchedTodaySensor(_Base):
    """Number of matched mails seen today."""

    _attr_translation_key = "matched_today"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: GmailReaderCoordinator) -> None:
        super().__init__(coordinator, "matched_today")

    @property
    def native_value(self) -> int:
        return self.coordinator.data["today_count"]
