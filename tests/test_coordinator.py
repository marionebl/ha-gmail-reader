"""Coordinator tests: event firing and de-duplication."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from .conftest import make_message


async def _poll(hass: HomeAssistant, minutes: int = 11) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=minutes))
    await hass.async_block_till_done()


async def test_first_poll_silent_then_one_event_per_new_message(
    hass, credentials, entry: MockConfigEntry, gmail, events
) -> None:
    """(a) No events on first poll; exactly one per new message afterwards."""
    gmail.add(make_message("m1", 1_700_000_000_000))
    gmail.add(make_message("m2", 1_700_000_100_000))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert len(events) == 0  # first poll records existing ids silently

    gmail.add(make_message("m3", 1_700_000_200_000, "Out for delivery"))
    gmail.add(make_message("m4", 1_700_000_300_000, "Delivered"))
    await _poll(hass)

    assert len(events) == 2
    assert [e.data["message_id"] for e in events] == ["m3", "m4"]
    data = events[0].data
    assert data["entry_id"] == entry.entry_id
    assert data["account"] == "reader@example.com"
    assert data["thread_id"] == "t-m3"
    assert data["sender"] == "Shop <shop@example.com>"
    assert data["subject"] == "Out for delivery"
    assert data["snippet"] == "snippet m3"
    assert data["internal_date_ms"] == 1_700_000_200_000
    assert data["date"]


async def test_second_poll_same_ids_fires_nothing(
    hass, credentials, entry: MockConfigEntry, gmail, events
) -> None:
    """(b) Polling again with identical ids fires nothing and refetches nothing."""
    gmail.add(make_message("m1", 1_700_000_000_000))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    gmail.add(make_message("m2", 1_700_000_100_000))
    await _poll(hass)
    assert len(events) == 1
    fetched_before = list(gmail.fetched)

    await _poll(hass, 22)
    await _poll(hass, 33)
    assert len(events) == 1
    assert gmail.fetched == fetched_before


async def test_restart_does_not_refire(
    hass, credentials, entry: MockConfigEntry, gmail, events
) -> None:
    """Seen ids are persisted: reload does not re-fire."""
    gmail.add(make_message("m1", 1_700_000_000_000))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    gmail.add(make_message("m2", 1_700_000_100_000))
    await _poll(hass)
    assert len(events) == 1

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await _poll(hass, 30)
    assert len(events) == 1
