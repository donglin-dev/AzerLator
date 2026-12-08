import json
import logging
import os
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from tempfile import NamedTemporaryFile

from azerlator import runtime
from azerlator.channel_services import choices_from_json
from azerlator.chat_source import SCOPED_CHANNELS, SELECTABLE_CHANNELS
from azerlator.languages import (
    TargetLanguage,
    UILanguage,
    chosen_languages,
    windows_display_language,
)
from azerlator.openai_client import ModelOption
from azerlator.window_placement import WindowBounds

logger = logging.getLogger(__name__)

NESTED_FIELDS = frozenset({
    "window", "live_channels", "live_channel_names", "backdrop_alpha", "daily_token_limit", "history_days",
    "live_text_size", "channel_services",
})
BACKDROP_LEVELS = (0.0, 0.1, 0.2, 0.25, 0.3, 0.4, 0.6, 0.8, 1.0)
DEFAULT_BACKDROP_ALPHA = 0.25
LIVE_TEXT_SIZES = ("standard", "large")
RETENTION_CHOICES = (7, 30, 90)
DEFAULT_RETENTION = 30


@dataclass(frozen=True)
class Settings:
    model_id: str = ""
    style_prompt: str = ""
    show_original: bool = True
    window: WindowBounds | None = None
    live_channels: tuple[str, ...] = SELECTABLE_CHANNELS
    live_channel_names: tuple[tuple[str, str], ...] = ()
    show_term_explanation: bool = True
    backdrop_alpha: float = DEFAULT_BACKDROP_ALPHA
    api_base_url: str = ""
    yield_to_game_windows: bool = True
    automate_game_chat: bool = False
    ui_language: str = ""
    target_language: str = ""
    daily_token_limit: int = 0
    save_history: bool = False
    history_whispers: bool = False
    history_days: int = DEFAULT_RETENTION
    live_text_size: str = LIVE_TEXT_SIZES[0]
    translation_service: str = ""
    channel_services: tuple[tuple[str, str, str], ...] = ()

    def available_model(self, options: Iterable[ModelOption]) -> str:
        return self.model_id if any(option.id == self.model_id for option in options) else ""


class SettingsStore:
    def __init__(self, directory: Path | None = None):
        directory = directory if directory is not None else Path(os.environ["LOCALAPPDATA"]) / "AzerLator"
        self.path = directory / "settings.json"

    def exists(self) -> bool:
        return self.path.exists()

    def load(self) -> Settings:
        return self.load_checked()[0]

    def load_checked(self) -> tuple[Settings, bool]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return Settings(), True
        except ValueError:
            return Settings(), False
        if not isinstance(data, dict):
            return Settings(), False
        defaults = Settings()
        values = {
            field.name: data[field.name] if type(data.get(field.name)) is type(getattr(defaults, field.name))
            else getattr(defaults, field.name)
            for field in fields(Settings) if field.name not in NESTED_FIELDS
        }
        return Settings(
            **values,
            window=WindowBounds.from_json(data.get("window")),
            live_channels=channel_types_from_json(data.get("live_channels", SELECTABLE_CHANNELS)),
            live_channel_names=channel_names_from_json(data.get("live_channel_names", ())),
            backdrop_alpha=backdrop_alpha_from_json(data.get("backdrop_alpha")),
            daily_token_limit=token_limit_from_json(data.get("daily_token_limit")),
            history_days=retention_from_json(data.get("history_days")),
            live_text_size=live_text_size_from_json(data.get("live_text_size")),
            channel_services=choices_from_json(data.get("channel_services")),
        ), True

    def save(self, settings: Settings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.path.parent, delete=False) as file:
            temporary = Path(file.name)
            try:
                file.write(json.dumps(asdict(settings), ensure_ascii=False).encode("utf-8"))
                file.close()
                temporary.replace(self.path)
            finally:
                file.close()
                temporary.unlink(missing_ok=True)


def settle_languages(
    store: SettingsStore, *, windows_language: Callable[[], int] = windows_display_language,
    installer_language: Callable[[], str] = runtime.installer_language,
) -> tuple[UILanguage, TargetLanguage]:
    upgraded = store.exists()
    try:
        settings, intact = store.load_checked()
    except OSError:
        settings, intact = Settings(), False
    ui, target = chosen_languages(
        settings.ui_language, settings.target_language, upgraded=upgraded, windows_language_id=windows_language(),
        installer_language=installer_language(),
    )
    if intact and (settings.ui_language, settings.target_language) != (ui.value, target.value):
        try:
            store.save(replace(settings, ui_language=ui.value, target_language=target.value))
        except OSError:
            logger.warning("The chosen languages could not be saved")
    return ui, target


def channel_types_from_json(value: object) -> tuple[str, ...]:
    if not isinstance(value, list | tuple) or not all(isinstance(channel, str) for channel in value):
        return SELECTABLE_CHANNELS
    return tuple(dict.fromkeys(channel for channel in value if channel in SELECTABLE_CHANNELS))


def channel_names_from_json(value: object) -> tuple[tuple[str, str], ...]:
    if not isinstance(value, list | tuple):
        return ()
    return tuple(dict.fromkeys(
        (channel, name) for channel, name in (
            entry for entry in value if isinstance(entry, list | tuple) and len(entry) == 2
        )
        if isinstance(channel, str) and channel in SCOPED_CHANNELS and isinstance(name, str) and name
    ))


def token_limit_from_json(value: object) -> int:
    return value if type(value) is int and value > 0 else 0


def backdrop_alpha_from_json(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or float(value) not in BACKDROP_LEVELS:
        return DEFAULT_BACKDROP_ALPHA
    return float(value)


def live_text_size_from_json(value: object) -> str:
    return value if isinstance(value, str) and value in LIVE_TEXT_SIZES else LIVE_TEXT_SIZES[0]


def retention_from_json(value: object) -> int:
    if type(value) is not int or value not in RETENTION_CHOICES:
        return DEFAULT_RETENTION
    return value
