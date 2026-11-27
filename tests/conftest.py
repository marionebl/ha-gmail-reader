"""Fixtures for Gmail Reader tests."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from typing import Any

import pytest

from homeassistant.components.application_credentials import (
    ClientCredential,
    async_import_client_credential,
)
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.gmail_reader.const import DOMAIN

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

CLIENT_ID = "client-id"
CLIENT_SECRET = "client-secret"
EMAIL = "reader@example.com"
API = "https://gmail.googleapis.com/gmail/v1/users/me"


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations: None) -> None:
    """Allow loading custom_components."""


@pytest.fixture
async def credentials(hass: HomeAssistant) -> None:
    """Register application credentials."""
    assert await async_setup_component(hass, "application_credentials", {})
    await async_import_client_credential(
        hass, DOMAIN, ClientCredential(CLIENT_ID, CLIENT_SECRET), "cred"
    )


@pytest.fixture
def entry() -> MockConfigEntry:
    """A config entry with a valid (unexpired) token."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=EMAIL,
        unique_id=EMAIL,
        data={
            "auth_implementation": "cred",
            "token": {
                "access_token": "access",
                "refresh_token": "refresh",
                "expires_at": time.time() + 3600,
                "expires_in": 3600,
                "scope": "https://www.googleapis.com/auth/gmail.readonly",
                "token_type": "Bearer",
            },
        },
    )


def make_message(msg_id: str, internal_ms: int, subject: str = "Your parcel") -> dict:
    """Build a metadata-format message resource."""
    return {
        "id": msg_id,
        "threadId": f"t-{msg_id}",
        "snippet": f"snippet {msg_id}",
        "internalDate": str(internal_ms),
        "payload": {
            "headers": [
                {"name": "From", "value": "Shop <shop@example.com>"},
                {"name": "Subject", "value": subject},
                {"name": "Date", "value": "Mon, 23 Nov 2026 10:00:00 +0000"},
            ]
        },
    }


class FakeGmail:
    """Mutable fake Gmail backend wired into aioclient_mock."""

    def __init__(self, aioclient_mock: AiohttpClientMocker) -> None:
        self.messages: dict[str, dict] = {}
        self.order: list[str] = []  # newest first
        self.full: dict[str, dict] = {}
        self.fetched: list[str] = []
        aioclient_mock.get(
            re.compile(re.escape(API) + r"/messages(\?.*)?$"), side_effect=self._list
        )
        aioclient_mock.get(
            re.compile(re.escape(API) + r"/messages/[^?]+"), side_effect=self._get
        )

    def add(self, msg: dict) -> None:
        self.messages[msg["id"]] = msg
        self.order.insert(0, msg["id"])

    async def _list(self, method, url, data):
        from tests.conftest import _json_response

        return _json_response({"messages": [{"id": i} for i in self.order]})

    async def _get(self, method, url, data):
        from tests.conftest import _json_response

        msg_id = url.path.rsplit("/", 1)[1]
        if url.query.get("format") == "full":
            return _json_response(self.full[msg_id])
        self.fetched.append(msg_id)
        return _json_response(self.messages[msg_id])


def _json_response(payload: Any):
    from pytest_homeassistant_custom_component.test_util.aiohttp import (
        AiohttpClientMockResponse,
    )

    return AiohttpClientMockResponse("GET", "https://x", json=payload)


@pytest.fixture
def gmail(aioclient_mock: AiohttpClientMocker) -> FakeGmail:
    """Fake Gmail backend."""
    return FakeGmail(aioclient_mock)


@pytest.fixture
def events(hass: HomeAssistant) -> list:
    """Collect gmail_reader_message events."""
    captured: list = []
    hass.bus.async_listen("gmail_reader_message", captured.append)
    return captured
