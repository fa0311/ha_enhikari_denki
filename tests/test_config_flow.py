"""Tests for the config flow."""

from aiohttp import ClientError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.enhikari_denki.api import LOGIN_URL
from custom_components.enhikari_denki.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import CUSTOMER_ID, PASSWORD, load

USER_INPUT = {CONF_USERNAME: f" {CUSTOMER_ID} ", CONF_PASSWORD: PASSWORD}


async def test_user_flow(hass: HomeAssistant, mock_site: AiohttpClientMocker) -> None:
    """A valid login creates an entry keyed by the customer ID."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"enひかり電気 {CUSTOMER_ID}"
    assert result["data"] == {CONF_USERNAME: CUSTOMER_ID, CONF_PASSWORD: PASSWORD}
    assert result["result"].unique_id == CUSTOMER_ID


@pytest.mark.parametrize(
    ("post", "error"),
    [
        ({"text": load("login.html")}, "invalid_auth"),
        ({"exc": ClientError}, "cannot_connect"),
        ({"text": "<html><body>メンテナンス中</body></html>"}, "unknown"),
    ],
)
async def test_user_flow_errors_then_recovers(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, post: dict, error: str
) -> None:
    """Each failure shows its error and the form can be submitted again."""
    aioclient_mock.get(LOGIN_URL, text=load("login.html"))
    aioclient_mock.post(LOGIN_URL, **post)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    aioclient_mock.clear_requests()
    aioclient_mock.get(LOGIN_URL, text=load("login.html"))
    aioclient_mock.post(LOGIN_URL, text=load("statements.html"))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_already_configured(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_site: AiohttpClientMocker
) -> None:
    """The same customer ID cannot be added twice."""
    config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_flow(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Re-authentication stores the new password after it is accepted."""
    config_entry.add_to_hass(hass)
    aioclient_mock.get(LOGIN_URL, text=load("login.html"))
    aioclient_mock.post(LOGIN_URL, text=load("login.html"))

    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "still-wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(LOGIN_URL, text=load("login.html"))
    aioclient_mock.post(LOGIN_URL, text=load("statements.html"))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new-password"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data == {
        CONF_USERNAME: CUSTOMER_ID,
        CONF_PASSWORD: "new-password",
    }
