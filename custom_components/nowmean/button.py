"""The button that sets the frame's clock (and memo strip) now."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import NowMeanConfigEntry
from .entity import NowMeanEntity
from .frame_io import async_sync_clock

PARALLEL_UPDATES = 0

SYNC_CLOCK = ButtonEntityDescription(
    key="sync_clock", translation_key="sync_clock", entity_category=EntityCategory.CONFIG
)


async def async_setup_entry(
    hass: HomeAssistant, entry: NowMeanConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the button."""
    async_add_entities([NowMeanSyncClockButton(entry, SYNC_CLOCK)])


class NowMeanSyncClockButton(NowMeanEntity, ButtonEntity):
    """Sets the clock of the secondary screen to Home Assistant's local time, with the current memo."""

    def __init__(self, entry: NowMeanConfigEntry, description: ButtonEntityDescription) -> None:
        """Initialize the button."""
        super().__init__(entry.runtime_data.coordinator, description)
        self._entry = entry

    async def async_press(self) -> None:
        """Set the clock now."""
        await async_sync_clock(self.hass, self._entry)
