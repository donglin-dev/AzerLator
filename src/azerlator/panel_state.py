from bisect import insort
from dataclasses import dataclass
from enum import StrEnum

from azerlator.api_errors import BROWSER_PAUSES
from azerlator.auth import APIKeyRejected, APIKeyRequired
from azerlator.channel_services import ChannelServices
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
from azerlator.translation_provider import (
    BROWSER_PROVIDERS,
    TranslationProvider,
    provider_from,
)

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
        self.pause_error: Exception | None = None
        self.limit_reached = False
        self.live_awaits_service = False
        self._live_before_pause = False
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

    def add_live_result(self, result: LiveTranslationResult, *, local: bool = False) -> bool:
        if result.tab != self._tab:
            return False
        results = self._results.setdefault(result.tab.tab_id, [])
        insort(results, result, key=lambda kept: kept.order)
        del results[:-TRANSCRIPT_LIMIT]
        if not local:
            self._record_success()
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
    def uses_browser(self) -> bool:
        return self.provider in BROWSER_PROVIDERS

    @property
    def active_model_id(self) -> str:
        return self.settings.translation_service if self.uses_browser else self.settings.model_id

    @property
    def limited(self) -> bool:
        return self.limit_reached and not self.uses_browser

    def live_policy(self) -> LiveTranslationPolicy:
        return LiveTranslationPolicy(
            enabled=self.live_enabled and not self.pause_reason and not self.limited,
            whispers=self.whispers_enabled,
            model_id=self.active_model_id,
            style_prompt=self.settings.style_prompt,
            channels=frozenset(self.settings.live_channels) | WHISPER_CHANNELS,
            channel_names=frozenset(self.settings.live_channel_names),
            explain_terms=self.settings.show_term_explanation,
            target=self.target_language,
            services=ChannelServices(self.provider),
        )

    def reply_request(self) -> TranslationRequest:
        return TranslationRequest(
            Direction.REPLY, self.reply_draft.strip(), self.settings.style_prompt, self.active_model_id,
            target=self.target_language,
        )

    def complete_reply(self, request: TranslationRequest, result: TranslationResult) -> None:
        self._reply = result
        self._reply_english = result.text
        self._translated_draft = request.text
        self._record_success()

    @property
    def copy_text(self) -> str | None:
        return self._reply_english

    def edit_reply(self, text: str) -> None:
        if self._reply_english is not None:
            self._reply_english = text

    @property
    def reply_is_previous(self) -> bool:
        return self._reply is not None and self._translated_draft != self.reply_draft.strip()

    def record_error(self, error: Exception) -> None:
        self.error = str(error)
        if isinstance(error, PAUSING_ERRORS):
            if self.pause_error is None:
                self._live_before_pause = self.live_enabled
            self.pause_error = error
            self.live_enabled = False

    @property
    def pause_reason(self) -> str:
        return str(self.pause_error) if self.pause_error is not None else ""

    def resume(self) -> None:
        self.error = ""
        self.pause_error = None

    def retry(self) -> None:
        if self.pause_error is not None:
            self.live_enabled = self._live_before_pause
        self.resume()

    @property
    def live_wanted(self) -> bool:
        return (self.live_enabled or self.live_awaits_service
                or (self.pause_error is not None and self._live_before_pause))

    def switch_live(self, on: bool) -> None:
        self.live_enabled = on
        self.live_awaits_service = False

    def carry_live_over(self) -> None:
        self.live_enabled = self.live_awaits_service = self.live_wanted

    def _record_success(self) -> None:
        if self.pause_error is None:
            self.error = ""


def _unchanged(message: ChatMessage, translation: TranslationResult | None) -> bool:
    return translation is not None and translation.text.strip() == message.text.strip()
