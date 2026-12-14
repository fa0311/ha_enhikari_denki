"""Data update coordinator for enひかり電気."""

from collections.abc import Callable
from datetime import datetime
import logging
from typing import override
from zoneinfo import ZoneInfo

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import slugify
from homeassistant.util.unit_conversion import EnergyConverter

from .api import (
    EnHikariDenkiAuthError,
    EnHikariDenkiClient,
    EnHikariDenkiError,
    MonthlyStatement,
)
from .const import CURRENCY, DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

# Statements are per calendar month in Japan, whatever the HA time zone is.
_TIME_ZONE = ZoneInfo("Asia/Tokyo")

type EnHikariDenkiConfigEntry = ConfigEntry[EnHikariDenkiCoordinator]


class EnHikariDenkiCoordinator(DataUpdateCoordinator[list[MonthlyStatement]]):
    """Fetch the monthly statements and store them as long-term statistics."""

    config_entry: EnHikariDenkiConfigEntry

    def __init__(self, hass: HomeAssistant, entry: EnHikariDenkiConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = EnHikariDenkiClient(
            # A dedicated session, because the login lives in its cookie jar.
            async_create_clientsession(hass),
            entry.data[CONF_USERNAME],
            entry.data[CONF_PASSWORD],
        )
        prefix = f"{DOMAIN}:{slugify(entry.unique_id)}"
        self.consumption_statistic_id = f"{prefix}_energy_consumption"
        self.cost_statistic_id = f"{prefix}_energy_cost"

    @property
    def latest(self) -> MonthlyStatement | None:
        """Return the most recent statement."""
        return self.data[-1] if self.data else None

    @override
    async def _async_update_data(self) -> list[MonthlyStatement]:
        try:
            statements = await self.client.async_get_statements()
        except EnHikariDenkiAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except EnHikariDenkiError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        await self._async_insert_statistics(
            statements,
            StatisticMetaData(
                mean_type=StatisticMeanType.NONE,
                has_sum=True,
                name=f"{self.config_entry.title} consumption",
                source=DOMAIN,
                statistic_id=self.consumption_statistic_id,
                unit_class=EnergyConverter.UNIT_CLASS,
                unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
            ),
            lambda statement: statement.usage_kwh,
        )
        await self._async_insert_statistics(
            statements,
            StatisticMetaData(
                mean_type=StatisticMeanType.NONE,
                has_sum=True,
                name=f"{self.config_entry.title} cost",
                source=DOMAIN,
                statistic_id=self.cost_statistic_id,
                unit_class=None,
                unit_of_measurement=CURRENCY,
            ),
            lambda statement: statement.total,
        )
        return statements

    async def _async_insert_statistics(
        self,
        statements: list[MonthlyStatement],
        metadata: StatisticMetaData,
        value_fn: Callable[[MonthlyStatement], float | None],
    ) -> None:
        """Add the months that are not in the recorder yet.

        Each month is stored at its first hour, with the running total as sum,
        so the site's 24-month window does not limit the history kept in HA.
        """
        statistic_id = metadata["statistic_id"]
        last = await get_instance(self.hass).async_add_executor_job(
            get_last_statistics, self.hass, 1, statistic_id, True, {"sum"}
        )
        last_start: float | None = None
        total = 0.0
        if last:
            last_start = last[statistic_id][0]["start"]
            total = last[statistic_id][0]["sum"] or 0.0

        statistics: list[StatisticData] = []
        for statement in statements:
            start = datetime(
                statement.month.year, statement.month.month, 1, tzinfo=_TIME_ZONE
            )
            if last_start is not None and start.timestamp() <= last_start:
                continue
            if (value := value_fn(statement)) is None:
                continue
            total += value
            statistics.append(StatisticData(start=start, state=value, sum=total))

        if statistics:
            _LOGGER.debug("Adding %s months to %s", len(statistics), statistic_id)
            async_add_external_statistics(self.hass, metadata, statistics)
