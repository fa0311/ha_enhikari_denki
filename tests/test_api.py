"""Tests for the site client and the statement parser."""

from datetime import date

from aiohttp import ClientError
from bs4 import BeautifulSoup
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.enhikari_denki.api import (
    LOGIN_URL,
    EnHikariDenkiAuthError,
    EnHikariDenkiClient,
    EnHikariDenkiConnectionError,
    EnHikariDenkiParseError,
    MonthlyStatement,
    parse_statements,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .conftest import CUSTOMER_ID, PASSWORD, load


def _client(hass: HomeAssistant) -> EnHikariDenkiClient:
    return EnHikariDenkiClient(async_create_clientsession(hass), CUSTOMER_ID, PASSWORD)


def test_parse_statements() -> None:
    """Statements come back oldest first, once each, with every column."""
    soup = BeautifulSoup(load("statements.html"), "html.parser")

    assert parse_statements(soup) == [
        MonthlyStatement(
            month=date(2026, 10, 1),
            total=3458.0,
            usage_kwh=100.0,
            basic_charge=390.0,
            energy_charge=3000.0,
            renewable_levy=418.0,
            renewable_levy_rate=4.18,
            discount=-350.0,
        ),
        MonthlyStatement(
            month=date(2026, 11, 1),
            total=10045.0,
            usage_kwh=250.0,
            basic_charge=1500.0,
            energy_charge=7500.5,
            renewable_levy=1044.5,
            renewable_levy_rate=4.18,
            discount=0.0,
        ),
    ]


def test_parse_no_statements() -> None:
    """A new contract without any statement is not an error."""
    soup = BeautifulSoup(load("no_statements.html"), "html.parser")

    assert parse_statements(soup) == []


def test_parse_unexpected_page() -> None:
    """A page without the statement section is reported, not ignored."""
    soup = BeautifulSoup("<html><body>メンテナンス中</body></html>", "html.parser")

    with pytest.raises(EnHikariDenkiParseError):
        parse_statements(soup)


async def test_login_posts_csrf_token_and_credentials(
    hass: HomeAssistant, mock_site: AiohttpClientMocker
) -> None:
    """The login form is submitted with the token taken from the login page."""
    statements = await _client(hass).async_get_statements()

    assert [statement.month for statement in statements] == [
        date(2026, 10, 1),
        date(2026, 11, 1),
    ]
    method, url, data, _headers = mock_site.mock_calls[-1]
    assert (method, str(url)) == ("POST", LOGIN_URL)
    assert data == {
        "_token": "test-csrf-token",
        "login": CUSTOMER_ID,
        "password": PASSWORD,
    }


async def test_rejected_login(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Being sent back to the login form means the credentials are wrong."""
    aioclient_mock.get(LOGIN_URL, text=load("login.html"))
    aioclient_mock.post(LOGIN_URL, text=load("login.html"))

    with pytest.raises(EnHikariDenkiAuthError):
        await _client(hass).async_get_statements()


@pytest.mark.parametrize("failure", [{"status": 503}, {"exc": ClientError}])
async def test_connection_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, failure: dict
) -> None:
    """HTTP errors and network failures are connection errors."""
    aioclient_mock.get(LOGIN_URL, **failure)

    with pytest.raises(EnHikariDenkiConnectionError):
        await _client(hass).async_get_statements()
