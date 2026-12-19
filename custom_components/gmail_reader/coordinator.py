"""Coordinator that polls Gmail and fires events for new matching mails."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta
import logging
from typing import Any

from aiohttp import ClientError

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    HomeAssistantError,
    OAuth2TokenRequestReauthError,
)
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    API_BASE,
    CONF_POLL_MINUTES,
    CONF_QUERY,
    DEFAULT_POLL_MINUTES,
    DEFAULT_QUERY,
    DOMAIN,
    EVENT_MESSAGE,
    MAX_BODY_CHARS,
    MAX_LIST_RESULTS,
    MAX_SEEN_IDS,
    MIN_POLL_MINUTES,
    STORAGE_VERSION,
)
from .html_text import html_to_text

_LOGGER = logging.getLogger(__name__)

METADATA_PARAMS = [
    ("format", "metadata"),
    ("metadataHeaders", "From"),
    ("metadataHeaders", "Subject"),
    ("metadataHeaders", "Date"),
]

type GmailReaderConfigEntry = ConfigEntry[GmailReaderCoordinator]


def _header(message: dict[str, Any], name: str) -> str:
    """Return a header value from a message resource."""
    for header in message.get("payload", {}).get("headers", []):
        if header.get("name", "").lower() == name.lower():
            return header.get("value", "")
    return ""


def _decode(data: str) -> str:
    """Decode Gmail's base64url body data."""
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")


def _find_plain_text(part: dict[str, Any]) -> str | None:
    """Return the first text/plain body found in a payload tree."""
    if part.get("mimeType") == "text/plain":
        data = part.get("body", {}).get("data")
        if data:
            return _decode(data)
    for sub in part.get("parts", []):
        if (found := _find_plain_text(sub)) is not None:
            return found
    return None


def _find_html(part: dict[str, Any]) -> str | None:
    """Return the first text/html body found in a payload tree."""
    if part.get("mimeType") == "text/html":
        data = part.get("body", {}).get("data")
        if data:
            return _decode(data)
    for sub in part.get("parts", []):
        if (found := _find_html(sub)) is not None:
            return found
    return None


class GmailReaderCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll Gmail for matching messages."""

    config_entry: GmailReaderConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: GmailReaderConfigEntry,
        session: config_entry_oauth2_flow.OAuth2Session,
    ) -> None:
        """Initialize the coordinator."""
        minutes = max(
            MIN_POLL_MINUTES, int(entry.options.get(CONF_POLL_MINUTES, DEFAULT_POLL_MINUTES))
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(minutes=minutes),
        )
        self.session = session
        self.account: str = entry.title
        self.query: str = entry.options.get(CONF_QUERY) or DEFAULT_QUERY
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._seen: list[str] = []
        self._newest_ms = 0
        self._last: dict[str, Any] | None = None
        self._today: dict[str, Any] = {"date": "", "count": 0}
        self._first_poll = True

    async def _async_setup(self) -> None:
        """Load persisted state."""
        stored = await self._store.async_load()
        if stored is not None:
            self._first_poll = False
            self._seen = list(stored.get("seen", []))
            self._newest_ms = int(stored.get("newest_internal_date_ms", 0))
            self._last = stored.get("last")
            self._today = stored.get("today", self._today)

    async def async_get(self, path: str, params: Any = None) -> dict[str, Any]:
        """GET a Gmail API path with a refreshing OAuth session."""
        try:
            resp = await self.session.async_request(
                "get", f"{API_BASE}{path}", params=params
            )
        except OAuth2TokenRequestReauthError as err:
            raise ConfigEntryAuthFailed("Re-authentication required") from err
        except ClientError as err:
            raise HomeAssistantError(f"Gmail request failed: {err}") from err
        if resp.status in (401, 403):
            raise ConfigEntryAuthFailed(f"Gmail rejected the credentials ({resp.status})")
        if resp.status >= 400:
            raise HomeAssistantError(f"Gmail returned HTTP {resp.status}")
        return await resp.json()

    async def _async_fetch_metadata(self, message_id: str) -> dict[str, Any]:
        """Fetch metadata for one message and flatten it."""
        msg = await self.async_get(f"/messages/{message_id}", METADATA_PARAMS)
        return {
            "message_id": msg["id"],
            "thread_id": msg.get("threadId", ""),
            "sender": _header(msg, "From"),
            "subject": _header(msg, "Subject"),
            "snippet": msg.get("snippet", ""),
            "date": _header(msg, "Date"),
            "internal_date_ms": int(msg.get("internalDate", 0)),
        }

    async def async_get_message_body(self, message_id: str) -> dict[str, Any]:
        """Return subject, sender, snippet, body text and links of a message (HTML mails are converted)."""
        msg = await self.async_get(f"/messages/{message_id}", [("format", "full")])
        payload = msg.get("payload", {})
        body = _find_plain_text(payload) or ""
        html = _find_html(payload)
        links: list[dict[str, str]] = []
        if html:
            html_text, links = html_to_text(html)
            body = body or html_text
        return {
            "subject": _header(msg, "Subject"),
            "sender": _header(msg, "From"),
            "snippet": msg.get("snippet", ""),
            "body": body[:MAX_BODY_CHARS],
            "links": links,
        }

    async def _async_update_data(self) -> dict[str, Any]:
        """Poll Gmail, fire events for unseen messages."""
        try:
            listing = await self.async_get(
                "/messages", {"q": self.query, "maxResults": MAX_LIST_RESULTS}
            )
        except ConfigEntryAuthFailed:
            raise
        except HomeAssistantError as err:
            raise UpdateFailed(str(err)) from err

        ids = [m["id"] for m in listing.get("messages", [])]  # newest first
        seen = set(self._seen)
        new_ids = [i for i in ids if i not in seen]

        try:
            if self._first_poll:
                # Record what exists without firing; fetch only the newest for the sensor.
                if ids:
                    meta = await self._async_fetch_metadata(ids[0])
                    self._record(meta)
                to_record = new_ids
            else:
                to_record = []
                # Oldest first so events arrive in chronological order.
                for message_id in reversed(new_ids):
                    meta = await self._async_fetch_metadata(message_id)
                    self._record(meta)
                    self.hass.bus.async_fire(
                        EVENT_MESSAGE,
                        {
                            "entry_id": self.config_entry.entry_id,
                            "account": self.account,
                            **meta,
                        },
                    )
                    self._seen.append(message_id)
        except ConfigEntryAuthFailed:
            raise
        except HomeAssistantError as err:
            await self._async_save()
            raise UpdateFailed(str(err)) from err

        self._seen.extend(reversed(to_record))
        self._seen = self._seen[-MAX_SEEN_IDS:]
        self._first_poll = False
        await self._async_save()
        return self._data()

    def _record(self, meta: dict[str, Any]) -> None:
        """Update newest-mail and today's counters."""
        ms = meta["internal_date_ms"]
        today = dt_util.now().date().isoformat()
        if self._today.get("date") != today:
            self._today = {"date": today, "count": 0}
        if not self._first_poll and (
            datetime.fromtimestamp(ms / 1000, dt_util.DEFAULT_TIME_ZONE).date().isoformat()
            == today
        ):
            self._today["count"] += 1
        if ms >= self._newest_ms:
            self._newest_ms = ms
            self._last = {
                "sender": meta["sender"],
                "subject": meta["subject"],
                "internal_date_ms": ms,
            }

    def _data(self) -> dict[str, Any]:
        today = dt_util.now().date().isoformat()
        return {
            "last": self._last,
            "today_count": self._today["count"] if self._today.get("date") == today else 0,
        }

    async def _async_save(self) -> None:
        await self._store.async_save(
            {
                "seen": self._seen[-MAX_SEEN_IDS:],
                "newest_internal_date_ms": self._newest_ms,
                "last": self._last,
                "today": self._today,
            }
        )
