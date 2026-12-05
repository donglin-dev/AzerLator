from azerlingo.panel_saved_settings import SavedSettings
from azerlingo.settings import Settings


class StyleControl:
    def __init__(self, saved: SavedSettings) -> None:
        self._saved = saved

    def style(self) -> str:
        return self._saved.state.settings.style_prompt

    def default(self) -> str:
        return Settings().style_prompt

    def save(self, style: str) -> bool:
        return self._saved.persist(style_prompt=style.strip())

    def reset(self) -> bool:
        return self._saved.persist(style_prompt=self.default())
