"""Config flow for the enひかり電気 integration."""

from collections.abc import Mapping
import logging
from typing import Any, override

import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    EnHikariDenkiAuthError,
    EnHikariDenkiClient,
    EnHikariDenkiConnectionError,
    EnHikariDenkiError,
)
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

_PASSWORD_SELECTOR = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
)
USER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_USERNAME): TextSelector(
            TextSelectorConfig(autocomplete="username")
        ),
        probatio.Required(CONF_PASSWORD): _PASSWORD_SELECTOR,
    }
)
REAUTH_SCHEMA = probatio.Schema({probatio.Required(CONF_PASSWORD): _PASSWORD_SELECTOR})


class EnHikariDenkiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for enひかり電気."""

    VERSION = 1

    async def _async_validate(self, customer_id: str, password: str) -> str | None:
        """Try to log in and return an error key, or None on success."""
        client = EnHikariDenkiClient(
            async_create_clientsession(self.hass), customer_id, password
        )
        try:
            await client.async_get_statements()
        except EnHikariDenkiAuthError:
            return "invalid_auth"
        except EnHikariDenkiConnectionError:
            return "cannot_connect"
        except EnHikariDenkiError:
            _LOGGER.exception("Unexpected response from enひかり電気")
            return "unknown"
        return None

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the customer ID and password."""
        errors: dict[str, str] = {}
        if user_input is not None:
            customer_id = user_input[CONF_USERNAME].strip()
            await self.async_set_unique_id(customer_id)
            self._abort_if_unique_id_configured()
            error = await self._async_validate(customer_id, user_input[CONF_PASSWORD])
            if error is None:
                return self.async_create_entry(
                    title=f"enひかり電気 {customer_id}",
                    data={
                        CONF_USERNAME: customer_id,
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                    },
                )
            errors["base"] = error

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication after the site rejected the password."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await self._async_validate(
                entry.data[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if error is None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
            errors["base"] = error

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={"customer_id": entry.data[CONF_USERNAME]},
        )
