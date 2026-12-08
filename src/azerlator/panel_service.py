import os
from dataclasses import dataclass, replace

from azerlator.auth import APIKeyRejected, APIKeyRequired
from azerlator.channel_services import (
    NAMED_CHANNEL,
    ROW_CHANNELS,
    WHISPER_ROW_CHANNEL,
    ChannelEntry,
    channel_entry,
)
from azerlator.credentials import CredentialStore
from azerlator.desktop_text import text as desktop
from azerlator.openai_client import (
    InvalidBaseURL,
    ModelUnavailable,
    QuotaExceeded,
    normalize_base_url,
)
from azerlator.panel_jobs import TranslationJobs
from azerlator.panel_saved_settings import SavedSettings
from azerlator.panel_text import channel_label, text
from azerlator.runtime import is_frozen
from azerlator.translation_provider import BROWSER_PROVIDERS, TranslationProvider

SETUP_ERRORS = (APIKeyRequired, APIKeyRejected, ModelUnavailable)


@dataclass(frozen=True)
class ServiceView:
    base_url: str
    key_saved: bool
    models: tuple[str, ...]
    model: str
    typed_model: bool
    busy: bool
    ready: bool
    error: str
    provider: TranslationProvider | None
    openai_usable: bool
    openai_error: str = ""


@dataclass(frozen=True)
class ChannelRow:
    entry: ChannelEntry
    label: str
    chosen: TranslationProvider | None


class ServiceControl:
    def __init__(self, saved: SavedSettings, jobs: TranslationJobs, credentials: CredentialStore) -> None:
        self._saved = saved
        self._state = saved.state
        self._jobs = jobs
        self._credentials = credentials

    def view(self) -> ServiceView:
        jobs = self._jobs
        settings = self._state.settings
        listed = next((label for label, option in jobs.models.items() if option.id == settings.model_id), "")
        return ServiceView(
            base_url=settings.api_base_url,
            key_saved=self._credentials.saved(),
            models=tuple(jobs.models),
            model=settings.model_id if jobs.typed_model else listed,
            typed_model=jobs.typed_model,
            busy=jobs.model_job is not None,
            ready=jobs.ready(),
            error=jobs.model_error or self._stopped_reason(),
            provider=self._state.provider,
            openai_usable=self._openai_usable(),
            openai_error=jobs.model_error or str(self._state.stops.get(TranslationProvider.OPENAI, "")),
        )

    def _stopped_reason(self) -> str:
        stops = self._state.stops
        return next((str(stops[provider]) for provider in self._state.services.in_order() if provider in stops), "")

    def _has_key(self) -> bool:
        return self._credentials.saved() or (not is_frozen() and bool(os.getenv("OPENAI_API_KEY", "").strip()))

    def _openai_usable(self) -> bool:
        return (bool(self._state.settings.model_id) and self._has_key()
                and not isinstance(self._state.stops.get(TranslationProvider.OPENAI), SETUP_ERRORS))

    def openai_needs_setup(self) -> bool:
        return TranslationProvider.OPENAI in self._state.services.used() and self.needs_setup(TranslationProvider.OPENAI)

    def save(self, base_url: str, new_key: str) -> str:
        return self._request_models(base_url, new_key, by_player=True)

    def _request_models(self, base_url: str, new_key: str, *, by_player: bool) -> str:
        if self._jobs.model_job is not None:
            return ""
        new_key = new_key.strip()
        try:
            address = normalize_base_url(base_url)
        except InvalidBaseURL as error:
            return str(error)
        if address != self._state.settings.api_base_url and not new_key:
            return text.BASE_URL_NEEDS_KEY
        self._jobs.request_models(address, new_key, by_player=by_player)
        return ""

    def choose_service(self, provider: TranslationProvider) -> bool:
        if provider is TranslationProvider.OPENAI and not self._openai_usable():
            return provider is self._state.provider
        with self._jobs.settled_together():
            if provider is not self._state.provider:
                if not self._saved.persist(translation_service=provider.value):
                    return False
                self._jobs.drop_reply()
                self._forget_unused_model_error()
            self._open(provider)
        return True

    def choose_channel_service(self, entry: ChannelEntry, provider: TranslationProvider | None) -> bool:
        services = self._state.services
        if provider is TranslationProvider.OPENAI and not self._openai_usable():
            return provider is services.chosen_for(entry)
        with self._jobs.settled_together():
            if provider is not services.chosen_for(entry):
                chosen = services.with_choice(entry, provider).chosen
                if not self._saved.persist(channel_services=tuple(
                        (channel, name, choice.value) for channel, name, choice in chosen)):
                    return False
                self._forget_unused_model_error()
            self._open(provider or services.default)
        return True

    def _forget_unused_model_error(self) -> None:
        if TranslationProvider.OPENAI not in self._state.services.used():
            self._jobs.model_error = ""

    def channel_rows(self) -> tuple[ChannelRow, ...]:
        services = self._state.services
        ticked = {channel_entry(*key) for key in self._state.settings.live_channel_names}
        chosen = {(channel, name) for channel, name, _provider in services.chosen}
        known = (*sorted(self._state.heard_channels), *sorted(ticked), *sorted(chosen))
        named = {name.casefold(): (channel, name) for channel, name in known if channel == NAMED_CHANNEL}
        labels = [((channel, ""), desktop.WHISPER_ROW if channel == WHISPER_ROW_CHANNEL else channel_label(channel))
                  for channel in ROW_CHANNELS]
        labels += [(named[key], named[key][1]) for key in sorted(named)]
        return tuple(ChannelRow(entry, label, services.chosen_for(entry)) for entry, label in labels)

    def _open(self, provider: TranslationProvider | None) -> None:
        if provider in BROWSER_PROVIDERS:
            self._state.resume(provider)
        elif provider is not None and (not self._jobs.connected(provider) or provider in self._state.stops):
            self._load_saved_service()

    def retry(self, provider: TranslationProvider) -> None:
        if provider in BROWSER_PROVIDERS or (
                self._jobs.prepared(provider) and isinstance(self._state.stops.get(provider), QuotaExceeded)):
            self._state.resume(provider)
            self._jobs.apply_policy()
        else:
            self._load_saved_service()

    def _recognize_openai_player(self) -> None:
        if not self._has_key() and not self._state.settings.model_id:
            return
        choice = TranslationProvider.OPENAI.value
        if not (self._saved.intact and self._saved.persist(translation_service=choice)):
            self._state.settings = replace(self._state.settings, translation_service=choice)

    def reload(self) -> None:
        if self._state.provider is None:
            self._recognize_openai_player()
        if TranslationProvider.OPENAI in self._state.services.used():
            self._load_saved_service()

    def _load_saved_service(self) -> None:
        error = self._request_models(self._state.settings.api_base_url, "", by_player=False)
        if error:
            self._jobs.model_error = error

    def needs_setup(self, provider: TranslationProvider | None = None) -> bool:
        provider = provider or self._state.provider
        if provider is None:
            return True
        if provider in self._state.stops:
            return isinstance(self._state.stops[provider], SETUP_ERRORS)
        return self._jobs.connected(provider) and not self._jobs.prepared(provider)

    def choose_model(self, label: str) -> bool:
        option = self._jobs.models.get(label)
        return option is not None and self._use_model(option.id)

    def type_model(self, model_id: str) -> bool:
        model_id = model_id.strip()
        if not self._jobs.typed_model or not model_id:
            return False
        return self._use_model(model_id)

    def _use_model(self, model_id: str) -> bool:
        first = {"translation_service": TranslationProvider.OPENAI.value} if self._state.provider is None else {}
        if not self._saved.persist(model_id=model_id, **first):
            return False
        self._jobs.model_error = ""
        if isinstance(self._state.stops.get(TranslationProvider.OPENAI), ModelUnavailable):
            self._state.resume(TranslationProvider.OPENAI)
        self._jobs.apply_policy()
        return True
