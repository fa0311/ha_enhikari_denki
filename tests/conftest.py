"""Fixtures for the enひかり電気 tests."""

from pathlib import Path

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.enhikari_denki.api import LOGIN_URL
from custom_components.enhikari_denki.const import DOMAIN
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME

FIXTURES = Path(__file__).parent / "fixtures"
CUSTOMER_ID = "CAF0000000000"
PASSWORD = "test-password"


def load(name: str) -> str:
    """Load an HTML fixture."""
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    recorder_mock: None, enable_custom_integrations: None
) -> None:
    """Let Home Assistant load the integration, with a recorder to write to.

    The recorder has to be requested before the hass fixture is created.
    """


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return a config entry for the test account."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"enひかり電気 {CUSTOMER_ID}",
        unique_id=CUSTOMER_ID,
        data={CONF_USERNAME: CUSTOMER_ID, CONF_PASSWORD: PASSWORD},
    )


@pytest.fixture
def mock_site(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Mock the site with a working login and two statements."""
    aioclient_mock.get(LOGIN_URL, text=load("login.html"))
    aioclient_mock.post(LOGIN_URL, text=load("statements.html"))
    return aioclient_mock
