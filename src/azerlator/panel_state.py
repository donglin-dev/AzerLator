from bisect import insort
from dataclasses import dataclass
from enum import StrEnum

from azerlator.api_errors import BROWSER_PAUSES
from azerlator.auth import APIKeyRejected, APIKeyRequired
from azerlator.channel_services import (
    NAMED_CHANNEL,
    ChannelEntry,
    ChannelServices,
    channel_entry,
    choices_from,
)
from azerlator.chat_source import (
    SCOPED_CHANNELS,
    WHISPER_CHANNELS,
    ChatMessage,
    ChatTab,
    MessageOrigin,
)
from azerlator.languages import TargetLanguage, target_language_from
from azerlator.live_translation import (
    LiveTranslationPolicy,
    LiveTranslationResult,
    PendingTranslation,
)
from azerlator.openai_client import ModelUnavailable, QuotaExceeded
from azerlator.settings import Settings
from azerlator.translation import Direction, TranslationRequest, TranslationResult
from azerlator.translation_provider import TranslationProvider, provider_from

PAUSING_ERRORS = (APIKeyRequired, APIKeyRejected, ModelUnavailable, QuotaExceeded, *BROWSER_PAUSES)
TRANSCRIPT_LIMIT = 80


class View(StrEnum):
    LIVE = "live"
    REPLY = "reply"
    SETTINGS = "settings"


@dataclass(frozen=True)
class TranslationRow:
    order: int
    channel: str
    sender: str
    text: str | None
    original: str | None
    explanation: str | None
    channel_name: str | None = None
    origin: MessageOrigin | None = None
    outgoing_whisper: bool = False


class PanelState:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.view = View.LIVE
        self.reply_draft = ""
        self.live_enabled = False
        self.whispers_enabled = False
        self.error = ""
        self.stops: dict[TranslationProvider, Exception] = {}
        self.dismissed: set[TranslationProvider] = set()
        self.limit_reached = False
        self.heard_channels: frozenset[ChannelEntry] = frozenset()
        self._tab: ChatTab | None = None
        self._results: dict[int, list[LiveTranslationResult]] = {}
        self._pending: tuple[PendingTranslation, ...] = ()
        self._reply: TranslationResult | None = None
        self._reply_english: str | None = None
        self._translated_draft = ""

    def change_view(self, view: View) -> None:
        self.view = view

    def observe_tab(self, tab: ChatTab | None) -> bool:
        if tab is None or tab == self._tab:
            return False
        if self._tab is not None and self._tab.session != tab.session:
            self._results.clear()
        self._pending = ()
        self._tab = tab
        return True

    @property
    def has_live_results(self) -> bool:
        return bool(self._results)

    def clear_live(self) -> None:
        self._results.clear()
        self._pending = ()

    def add_live_result(
        self, result: LiveTranslationResult, *, local: bool = False, provider: TranslationProvider | None = None,
    ) -> bool:
        if result.tab != self._tab:
            return False
        results = self._results.setdefault(result.tab.tab_id, [])
        insort(results, result, key=lambda kept: kept.order)
        del results[:-TRANSCRIPT_LIMIT]
        if not local:
            self._record_success(provider)
        return results[0].order <= result.order

    def set_pending_messages(self, pending: tuple[PendingTranslation, ...]) -> bool:
        if pending == self._pending:
            return False
        self._pending = pending
        return self.settings.show_original

    def visible_translations(self) -> tuple[TranslationRow, ...]:
        if self._tab is None:
            return ()
        results = self._results.get(self._tab.tab_id, [])
        rows = {result.order: self._translation_row(result.order, result.message, result.translation)
                for result in results}
        if self.settings.show_original:
            for item in self._pending:
                rows.setdefault(item.order, self._translation_row(item.order, item.message, None))
        return tuple(rows[order] for order in sorted(rows))

    def _translation_row(
        self, order: int, message: ChatMessage, translation: TranslationResult | None,
    ) -> TranslationRow:
        return TranslationRow(
            order,
            message.channel, message.sender, translation.text if translation else None,
            message.text if self.settings.show_original and not _unchanged(message, translation) else None,
            translation.term_explanation if translation and self.settings.show_term_explanation else None,
            message.channel_scope if message.channel in SCOPED_CHANNELS else None,
            message.origin,
            message.outgoing_whisper,
        )

    @property
    def target_language(self) -> TargetLanguage:
        return target_language_from(self.settings.target_language) or TargetLanguage.ZH_HANS

    @property
    def provider(self) -> TranslationProvider | None:
        return provider_from(self.settings.translation_service)

    @property
    def services(self) -> ChannelServices:
        return ChannelServices(self.provider, choices_from(self.settings.channel_services))

    def hear(self, messages: list[ChatMessage]) -> None:
        self.heard_channels |= {channel_entry(message.channel, message.channel_scope) for message in messages
                                if message.channel == NAMED_CHANNEL and message.channel_scope}

    def translating(self) -> dict[TranslationProvider, frozenset[ChannelEntry]]:
        services = self.services
        entries = {channel_entry(channel, None) for channel in self.settings.live_channels}
        entries |= {channel_entry(channel, name) for channel, name in self.settings.live_channel_names}
        if NAMED_CHANNEL in self.settings.live_channels:
            entries |= {(channel, name) for channel, name, _provider in services.chosen if channel == NAMED_CHANNEL}
        if self.whispers_enabled:
            entries |= {channel_entry(channel, None) for channel in WHISPER_CHANNELS}
        entries = {(channel, name.casefold()): (channel, name) for channel, name in sorted(entries)}.values()
        found = {provider: frozenset(entry for entry in entries if services.service_for(*entry) is provider)
                 for provider in services.used()}
        found = {provider: channels for provider, channels in found.items() if channels}
        return found or ({} if self.provider is None else {self.provider: frozenset()})

    @property
    def over_limit(self) -> frozenset[TranslationProvider]:
        return frozenset({TranslationProvider.OPENAI}) if self.limit_reached else frozenset()

    def live_policy(self, *, unready: frozenset[TranslationProvider] = frozenset()) -> LiveTranslationPolicy:
        return LiveTranslationPolicy(
            enabled=self.live_enabled,
            whispers=self.whispers_enabled,
            model_id=self.settings.model_id,
            style_prompt=self.settings.style_prompt,
            channels=frozenset(self.settings.live_channels) | WHISPER_CHANNELS,
            channel_names=frozenset(self.settings.live_channel_names),
            explain_terms=self.settings.show_term_explanation,
            target=self.target_language,
            services=self.services,
            stopped=self.stops.keys() | unready | self.over_limit,
        )

    def reply_request(self) -> TranslationRequest:
        return TranslationRequest(
            Direction.REPLY, self.reply_draft.strip(), self.settings.style_prompt, self.settings.model_id,
            target=self.target_language,
        )

    def complete_reply(
        self, request: TranslationRequest, result: TranslationResult, provider: TranslationProvider | None = None,
    ) -> None:
        self._reply = result
        self._reply_english = result.text
        self._translated_draft = request.text
        self._record_success(provider)

    @property
    def copy_text(self) -> str | None:
        return self._reply_english

    def edit_reply(self, text: str) -> None:
        if self._reply_english is not None:
            self._reply_english = text

    @property
    def reply_is_previous(self) -> bool:
        return self._reply is not None and self._translated_draft != self.reply_draft.strip()

    @property
    def error(self) -> str:
        return self._error

    @error.setter
    def error(self, message: str) -> None:
        self._error = message
        self._error_source: TranslationProvider | None = None

    def record_error(self, error: Exception, provider: TranslationProvider | None = None) -> None:
        stopped = provider or self.provider
        if stopped is not None and isinstance(error, PAUSING_ERRORS):
            self._forget_error(stopped)
            if stopped not in self.stops:
                self.dismissed.discard(stopped)
            self.stops[stopped] = error
            return
        self.error = str(error)
        self._error_source = provider

    def _forget_error(self, provider: TranslationProvider | None) -> None:
        if self._error_source in (None, provider):
            self.error = ""

    @property
    def pause_error(self) -> Exception | None:
        return None if self.provider is None else self.stops.get(self.provider)

    @property
    def pause_reason(self) -> str:
        return str(self.pause_error) if self.pause_error is not None else ""

    def resume(self, provider: TranslationProvider) -> None:
        self._forget_error(provider)
        self.stops.pop(provider, None)

    def switch_live(self, on: bool) -> None:
        self.live_enabled = on
        if on:
            self.dismissed.clear()

    def _record_success(self, provider: TranslationProvider | None) -> None:
        self._forget_error(provider)


def _unchanged(message: ChatMessage, translation: TranslationResult | None) -> bool:
    return translation is not None and translation.text.strip() == message.text.strip()
