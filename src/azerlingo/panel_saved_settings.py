from collections.abc import Callable
from dataclasses import replace

from azerlingo.panel_state import PanelState
from azerlingo.panel_text import text
from azerlingo.settings import Settings, SettingsStore
from azerlingo.window_placement import WindowBounds


class SavedSettings:
    def __init__(self, store: SettingsStore, on_change: Callable[[], None]) -> None:
        self._store = store
        self._on_change = on_change
        try:
            settings, self.intact = store.load_checked()
            self.state = PanelState(settings)
        except OSError:
            self.intact = False
            self.state = PanelState(Settings())
            self.state.record_error(OSError(text.SETTINGS_UNREADABLE))

    def persist(self, **changes) -> bool:
        settings = replace(self.state.settings, **changes)
        try:
            self._store.save(settings)
        except OSError:
            self.state.record_error(OSError(text.SETTINGS_UNSAVED))
            return False
        self.state.settings = settings
        self.intact = True
        self.state.error = ""
        self._on_change()
        return True

    def save_window(self, bounds: WindowBounds | None) -> None:
        if not self.intact or bounds is None or bounds == self.state.settings.window:
            return
        settings = replace(self.state.settings, window=bounds)
        try:
            self._store.save(settings)
        except OSError:
            self.state.record_error(OSError(text.SETTINGS_UNSAVED))
            return
        self.state.settings = settings
