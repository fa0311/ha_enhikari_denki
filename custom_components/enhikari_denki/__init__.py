"""The enひかり電気 integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import EnHikariDenkiConfigEntry, EnHikariDenkiCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(
    hass: HomeAssistant, entry: EnHikariDenkiConfigEntry
) -> bool:
    """Set up enひかり電気 from a config entry."""
    coordinator = EnHikariDenkiCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: EnHikariDenkiConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
