"""Service tests."""

from __future__ import annotations

import base64

import pytest

from homeassistant.exceptions import ServiceValidationError

from custom_components.gmail_reader.const import DOMAIN

from .conftest import make_message


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


async def test_get_message_returns_decoded_body(hass, credentials, entry, gmail) -> None:
    """(d) Body is decoded from a nested multipart payload; subject/sender returned."""
    gmail.add(make_message("m1", 1_700_000_000_000))
    gmail.full["m1"] = {
        "id": "m1",
        "snippet": "Hello snip",
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "Shop <shop@example.com>"},
                {"name": "Subject", "value": "Dein Paket ist unterwegs"},
            ],
            "parts": [
                {"mimeType": "text/html", "body": {"data": _b64("<p>html</p>")}},
                {
                    "mimeType": "multipart/related",
                    "parts": [
                        {
                            "mimeType": "text/plain",
                            "body": {"data": _b64("Hallo, Zustellung heute. Grüße ß")},
                        }
                    ],
                },
            ],
        },
    }
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.services.async_call(
        DOMAIN,
        "get_message",
        {"entry_id": entry.entry_id, "message_id": "m1"},
        blocking=True,
        return_response=True,
    )
    assert result == {
        "subject": "Dein Paket ist unterwegs",
        "sender": "Shop <shop@example.com>",
        "snippet": "Hello snip",
        "body": "Hallo, Zustellung heute. Grüße ß",
    }


async def test_get_message_truncates_and_rejects_unknown_entry(
    hass, credentials, entry, gmail
) -> None:
    """Body is capped at 4000 chars; unknown entry id raises."""
    gmail.add(make_message("m1", 1_700_000_000_000))
    gmail.full["m1"] = {
        "id": "m1",
        "payload": {"mimeType": "text/plain", "headers": [], "body": {"data": _b64("x" * 5000)}},
    }
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.services.async_call(
        DOMAIN,
        "get_message",
        {"entry_id": entry.entry_id, "message_id": "m1"},
        blocking=True,
        return_response=True,
    )
    assert len(result["body"]) == 4000
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "get_message",
            {"entry_id": "nope", "message_id": "m1"},
            blocking=True,
            return_response=True,
        )
