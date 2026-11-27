"""The memo strip under the clock: a line or two of text."""

from __future__ import annotations

from homeassistant.components.text import TextEntity, TextEntityDescription, TextMode
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import NowMeanConfigEntry
from .entity import NowMeanEntity
from .frame_io import async_sync_clock

PARALLEL_UPDATES = 0

MEMO = TextEntityDescription(
    key="memo", translation_key="memo", entity_category=EntityCategory.CONFIG, native_max=120, mode=TextMode.TEXT
)


async def async_setup_entry(
    hass: HomeAssistant, entry: NowMeanConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the memo."""
    async_add_entities([NowMeanMemo(entry, MEMO)])


class NowMeanMemo(NowMeanEntity, TextEntity, RestoreEntity):
    """The memo text; setting it sends it to the frame with the clock. Empty hides the strip."""

    def __init__(self, entry: NowMeanConfigEntry, description: TextEntityDescription) -> None:
        """Initialize the memo."""
        super().__init__(entry.runtime_data.coordinator, description)
        self._entry = entry

    async def async_added_to_hass(self) -> None:
        """Take back the memo from before a restart (the frame still shows it; nothing is sent)."""
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None and state.state not in ("unknown", "unavailable"):
            self._entry.runtime_data.memo = state.state

    @property
    def native_value(self) -> str:
        """The memo text."""
        return self._entry.runtime_data.memo

    async def async_set_value(self, value: str) -> None:
        """Send the new memo (with the clock) and keep it."""
        previous = self._entry.runtime_data.memo
        self._entry.runtime_data.memo = value.strip()
        try:
            await async_sync_clock(self.hass, self._entry)
        except Exception:
            self._entry.runtime_data.memo = previous
            raise
        self.async_write_ha_state()
