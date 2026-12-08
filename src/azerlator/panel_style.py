from azerlator.panel_saved_settings import SavedSettings
from azerlator.settings import Settings
from azerlator.translation_provider import TranslationProvider


class StyleControl:
    def __init__(self, saved: SavedSettings) -> None:
        self._saved = saved

    def services(self) -> frozenset[TranslationProvider]:
        return self._saved.state.services.used()

    def style(self) -> str:
        return self._saved.state.settings.style_prompt

    def default(self) -> str:
        return Settings().style_prompt

    def save(self, style: str) -> bool:
        return self._saved.persist(style_prompt=style.strip())

    def reset(self) -> bool:
        return self._saved.persist(style_prompt=self.default())
