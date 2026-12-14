"""Tests for setup, sensors, statistics and diagnostics."""

from datetime import UTC, datetime

from aiohttp import ClientError
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.enhikari_denki.api import LOGIN_URL
from custom_components.enhikari_denki.const import DOMAIN, UPDATE_INTERVAL
from custom_components.enhikari_denki.diagnostics import (
    async_get_config_entry_diagnostics,
)
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import CUSTOMER_ID, PASSWORD, load

CONSUMPTION_ID = f"{DOMAIN}:caf0000000000_energy_consumption"
COST_ID = f"{DOMAIN}:caf0000000000_energy_cost"
# The first hour of each statement month in Japan, as UTC.
OCTOBER = datetime(2026, 9, 30, 15, tzinfo=UTC).timestamp()
NOVEMBER = datetime(2026, 10, 31, 15, tzinfo=UTC).timestamp()
DECEMBER = datetime(2026, 11, 30, 15, tzinfo=UTC).timestamp()


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _statistics(hass: HomeAssistant) -> dict[str, list[tuple]]:
    await async_wait_recording_done(hass)
    stats = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(2026, 1, 1, tzinfo=UTC),
        None,
        {CONSUMPTION_ID, COST_ID},
        "hour",
        None,
        {"state", "sum"},
    )
    return {
        statistic_id: [(row["start"], row["state"], row["sum"]) for row in rows]
        for statistic_id, rows in stats.items()
    }


def _state(hass: HomeAssistant, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{CUSTOMER_ID}_{key}"
    )
    assert entity_id is not None
    return hass.states.get(entity_id).state


async def test_sensors_show_latest_statement(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_site: AiohttpClientMocker
) -> None:
    """Every sensor reflects the most recent month on the page."""
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    assert {
        key: _state(hass, key)
        for key in (
            "billing_month",
            "energy_usage",
            "total_cost",
            "basic_charge",
            "energy_charge",
            "renewable_levy",
            "discount",
            "renewable_levy_rate",
        )
    } == {
        "billing_month": "2026-11-01",
        "energy_usage": "250.0",
        "total_cost": "10045.0",
        "basic_charge": "1500.0",
        "energy_charge": "7500.5",
        "renewable_levy": "1044.5",
        "discount": "0.0",
        "renewable_levy_rate": "4.18",
    }


async def test_statistics_are_backfilled_once(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_site: AiohttpClientMocker
) -> None:
    """All months are imported with a running sum, and not imported twice."""
    await _setup(hass, config_entry)
    expected = {
        CONSUMPTION_ID: [(OCTOBER, 100.0, 100.0), (NOVEMBER, 250.0, 350.0)],
        COST_ID: [(OCTOBER, 3458.0, 3458.0), (NOVEMBER, 10045.0, 13503.0)],
    }
    assert await _statistics(hass) == expected

    await config_entry.runtime_data.async_refresh()

    assert await _statistics(hass) == expected


async def test_new_month_continues_the_sum(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_site: AiohttpClientMocker
) -> None:
    """A newly published month is appended on top of the stored total."""
    await _setup(hass, config_entry)
    await async_wait_recording_done(hass)
    december = (
        load("statements.html")
        .replace("2026年11月分", "2026年12月分")
        .replace("250.0", "300.0")
        .replace("10045", "12000")
    )
    mock_site.clear_requests()
    mock_site.get(LOGIN_URL, text=load("login.html"))
    mock_site.post(LOGIN_URL, text=december)

    await config_entry.runtime_data.async_refresh()

    stats = await _statistics(hass)
    assert stats[CONSUMPTION_ID][-1] == (DECEMBER, 300.0, 650.0)
    assert stats[COST_ID][-1] == (DECEMBER, 12000.0, 25503.0)
    assert _state(hass, "billing_month") == "2026-12-01"


async def test_no_statements_yet(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """A contract without statements loads, with unavailable sensors."""
    aioclient_mock.get(LOGIN_URL, text=load("login.html"))
    aioclient_mock.post(LOGIN_URL, text=load("no_statements.html"))

    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    assert _state(hass, "energy_usage") == STATE_UNAVAILABLE
    assert await _statistics(hass) == {}


async def test_rejected_password_starts_reauth(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """A rejected login asks the user for a new password."""
    aioclient_mock.get(LOGIN_URL, text=load("login.html"))
    aioclient_mock.post(LOGIN_URL, text=load("login.html"))

    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_site_down_retries_setup(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """A network failure during setup is retried instead of failing for good."""
    aioclient_mock.get(LOGIN_URL, exc=ClientError)

    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_sensors_unavailable_while_site_is_down(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_site: AiohttpClientMocker
) -> None:
    """A failed poll marks the sensors unavailable until the next good one."""
    await _setup(hass, config_entry)
    mock_site.clear_requests()
    mock_site.get(LOGIN_URL, exc=ClientError)

    async_fire_time_changed(hass, dt_util.utcnow() + UPDATE_INTERVAL)
    await hass.async_block_till_done()

    assert _state(hass, "energy_usage") == STATE_UNAVAILABLE


async def test_diagnostics_redact_the_account(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_site: AiohttpClientMocker
) -> None:
    """Diagnostics carry the statements but neither the ID nor the password."""
    await _setup(hass, config_entry)

    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)

    assert len(diagnostics["statements"]) == 2
    assert CUSTOMER_ID not in str(diagnostics)
    assert PASSWORD not in str(diagnostics)


async def test_unload(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_site: AiohttpClientMocker
) -> None:
    """The entry unloads cleanly."""
    await _setup(hass, config_entry)

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED
