"""Config flow for Gmail Reader."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any, cast

import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigEntry,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_TOKEN
from homeassistant.core import callback
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    API_BASE,
    CONF_POLL_MINUTES,
    CONF_QUERY,
    DEFAULT_POLL_MINUTES,
    DEFAULT_QUERY,
    DOMAIN,
    MIN_POLL_MINUTES,
    SCOPE,
)


class OAuth2FlowHandler(
    config_entry_oauth2_flow.AbstractOAuth2FlowHandler, domain=DOMAIN
):
    """Handle Google OAuth2 authentication for Gmail Reader."""

    DOMAIN = DOMAIN

    @property
    def logger(self) -> logging.Logger:
        """Return logger."""
        return logging.getLogger(__name__)

    @property
    def extra_authorize_data(self) -> dict[str, Any]:
        """Extra parameters for the authorize URL."""
        return {
            "scope": SCOPE,
            # Ensure a refresh token is returned
            "access_type": "offline",
            "prompt": "consent",
        }

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return GmailReaderOptionsFlow()

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauth."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm reauth dialog."""
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm")
        return await self.async_step_user()

    async def async_oauth_create_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Create or update the entry once the token is obtained."""
        resp = await async_get_clientsession(self.hass).get(
            f"{API_BASE}/profile",
            headers={"Authorization": f"Bearer {data[CONF_TOKEN][CONF_ACCESS_TOKEN]}"},
        )
        if resp.status != 200:
            return self.async_abort(reason="cannot_connect")
        email = (await resp.json())["emailAddress"]

        await self.async_set_unique_id(email)
        if self.source != SOURCE_REAUTH:
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=email, data=data)

        reauth_entry = self._get_reauth_entry()
        self._abort_if_unique_id_mismatch(
            reason="wrong_account",
            description_placeholders={"email": cast(str, reauth_entry.unique_id)},
        )
        return self.async_update_reload_and_abort(reauth_entry, data=data)


class GmailReaderOptionsFlow(OptionsFlow):
    """Options: search query and poll interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        opts = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_QUERY, default=opts.get(CONF_QUERY, DEFAULT_QUERY)
                ): str,
                vol.Required(
                    CONF_POLL_MINUTES,
                    default=opts.get(CONF_POLL_MINUTES, DEFAULT_POLL_MINUTES),
                ): vol.All(vol.Coerce(int), vol.Range(min=MIN_POLL_MINUTES)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
