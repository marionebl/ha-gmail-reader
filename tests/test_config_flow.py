"""Config flow tests."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_entry_oauth2_flow

from custom_components.gmail_reader.const import DOMAIN

from .conftest import API, CLIENT_ID, EMAIL

TOKEN_URI = "https://oauth2.googleapis.com/token"
REDIRECT = "https://example.com/auth/external/callback"


async def test_flow_creates_entry_with_email_title(
    hass: HomeAssistant,
    hass_client_no_auth,
    aioclient_mock,
    credentials,
    current_request_with_host,
) -> None:
    """(c) Entry title and unique id are the account email from the profile."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    state = config_entry_oauth2_flow._encode_jwt(
        hass, {"flow_id": result["flow_id"], "redirect_uri": REDIRECT}
    )
    assert result["type"] is FlowResultType.EXTERNAL_STEP
    assert "scope=https://www.googleapis.com/auth/gmail.readonly" in result["url"]
    assert "access_type=offline" in result["url"]
    assert "prompt=consent" in result["url"]
    assert f"client_id={CLIENT_ID}" in result["url"]

    client = await hass_client_no_auth()
    resp = await client.get(f"/auth/external/callback?code=abcd&state={state}")
    assert resp.status == 200

    aioclient_mock.post(
        TOKEN_URI,
        json={
            "refresh_token": "mock-refresh-token",
            "access_token": "mock-access-token",
            "type": "Bearer",
            "expires_in": 60,
        },
    )
    aioclient_mock.get(f"{API}/profile", json={"emailAddress": EMAIL})

    with patch(
        "custom_components.gmail_reader.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"])

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == EMAIL
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.unique_id == EMAIL
    assert entry.data["token"]["access_token"] == "mock-access-token"
