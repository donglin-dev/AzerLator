from bisect import insort
from collections import OrderedDict, deque
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace
from itertools import count
from threading import Lock
from time import monotonic
from typing import Protocol

from azerlator.abbreviations import lookup
from azerlator.channel_services import ChannelServices
from azerlator.chat_source import (
    CHANNELS,
    SCOPED_CHANNELS,
    WHISPER_CHANNELS,
    ChatMessage,
    ChatTab,
)
from azerlator.languages import TargetLanguage
from azerlator.message_language import needs_no_translation
from azerlator.translation import (
    Direction,
    TranslationRequest,
    TranslationResult,
)
from azerlator.translation_provider import BROWSER_PROVIDERS, TranslationProvider

MAX_ATTEMPTS = 3
QUEUE_LIMIT = 128
LONGEST_REQUESTED_WAIT = 60.0
BACKOFF_STEPS = (1.0, 2.0, 4.0, 8.0, 16.0, 30.0)
CONTEXT_FREE_CHANNELS = frozenset({"bnet_whisper", "community", "trade"})
BUSY_CHANNELS = frozenset({"general", "trade", "channel"})
BUSY_CHANNEL_WAIT = 15.0

ALL_OPENAI = ChannelServices(TranslationProvider.OPENAI)

type ChannelKey = tuple[str, str | None]


def channel_key(message: ChatMessage) -> ChannelKey:
    return message.channel, message.channel_scope if message.channel in SCOPED_CHANNELS else None


@dataclass(frozen=True)
class LiveTranslationPolicy:
    enabled: bool = False
    whispers: bool = False
    model_id: str = ""
    style_prompt: str = ""
    channels: frozenset[str] = CHANNELS
    channel_names: frozenset[tuple[str, str]] = frozenset()
    explain_terms: bool = True
    target: TargetLanguage = TargetLanguage.ZH_HANS
    services: ChannelServices = ALL_OPENAI
    stopped: frozenset[TranslationProvider] = frozenset()

    def allows_channel(self, channel: str, scope: str | None = None) -> bool:
        return (self.enabled and self.permits_channel(channel, scope)
                and self.services.service_for(channel, scope) not in self.stopped)

    def permits_channel(self, channel: str, scope: str | None = None) -> bool:
        service = self.services.service_for(channel, scope)
        if service is None or (service is TranslationProvider.OPENAI and not self.model_id.strip()):
            return False
        return self._selects(channel, scope)

    def allows(self, message: ChatMessage) -> bool:
        return self.allows_channel(*channel_key(message))

    def _selects(self, channel: str, scope: str | None) -> bool:
        if channel not in CHANNELS:
            return False
        if channel in WHISPER_CHANNELS:
            return self.whispers
        return channel in self.channels or (
            channel in SCOPED_CHANNELS and scope is not None and (channel, scope) in self.channel_names
        )


@dataclass(frozen=True)
class LiveTranslationResult:
    tab: ChatTab
    message: ChatMessage
    translation: TranslationResult
    order: int


@dataclass(frozen=True)
class PendingTranslation:
    order: int
    message: ChatMessage
    context: tuple[str, ...]
    service: TranslationProvider
    attempts: int = 0
    received_at: float = 0.0


@dataclass(frozen=True)
class LiveTask:
    item: PendingTranslation
    tab: ChatTab
    policy: LiveTranslationPolicy
    grant: int
    clears: int
    translator: ChatTranslator

    @property
    def service(self) -> TranslationProvider:
        return self.item.service

    @property
    def message(self) -> ChatMessage:
        return self.item.message

    def as_written(self) -> LiveTranslationResult:
        return shown_as_written(self.tab, self.item.message, self.item.order)


def shown_as_written(tab: ChatTab, message: ChatMessage, order: int) -> LiveTranslationResult:
    return LiveTranslationResult(tab, message, TranslationResult(message.text), order)


class ChatTranslator(Protocol):
    def translate(
        self, request: TranslationRequest, *, before_submit: Callable[[], None] | None = None,
    ) -> TranslationResult: ...


class SubmissionCancelled(Exception):
    pass


class RateLimitHold:
    def __init__(self, clock: Callable[[], float] = monotonic):
        self._clock = clock
        self._until = 0.0
        self._held_since = float("-inf")
        self._backoffs = 0

    def ready(self) -> bool:
        return self._clock() >= self._until

    def limit(self, requested: float | None, *, sent_at: float) -> float:
        now = self._clock()
        if sent_at < self._held_since:
            return max(0.0, self._until - now)
        if requested is not None and requested > 0:
            delay = min(requested, LONGEST_REQUESTED_WAIT)
        else:
            delay = BACKOFF_STEPS[min(self._backoffs, len(BACKOFF_STEPS) - 1)]
            self._backoffs += 1
        self._held_since = now
        self._until = max(self._until, now + delay)
        return delay

    def succeed(self, *, sent_at: float) -> None:
        if sent_at >= self._held_since:
            self._backoffs = 0


class LiveTranslation:
    def __init__(
        self, services: Mapping[TranslationProvider, ChatTranslator] | None = None, *,
        sequence: Iterator[int] | None = None, clock: Callable[[], float] = monotonic,
    ):
        self._services = dict(services or {})
        self._clock = clock
        self._sequence = sequence if sequence is not None else count(1)
        self._lock = Lock()
        self._policy = LiveTranslationPolicy()
        self._grants: dict[ChannelKey, int] = {(channel, None): 0 for channel in CHANNELS}
        self._since_snapshot: list[LiveTranslationPolicy] = [self._policy]
        self._last_tab: ChatTab | None = None
        self._active_tab: ChatTab | None = None
        self._pending: list[PendingTranslation] = []
        self._local: list[LiveTranslationResult] = []
        self._history: OrderedDict[tuple[str, str | None], deque[str]] = OrderedDict()
        self._reserved: set[int] = set()
        self._running: dict[int, PendingTranslation] = {}
        self._overflow = 0
        self._clears = 0

    @property
    def overflow(self) -> int:
        with self._lock:
            return self._overflow

    def pending_items(self) -> tuple[PendingTranslation, ...]:
        with self._lock:
            return tuple(sorted((*self._running.values(), *self._pending), key=lambda item: item.order))

    def configure(self, policy: LiveTranslationPolicy) -> None:
        with self._lock:
            previous = self._policy
            self._policy = policy
            self._hand_over(lambda channel, scope: previous.services.service_for(channel, scope)
                            is not policy.services.service_for(channel, scope))
            keys = self._grants.keys() | policy.channel_names | previous.channel_names
            for key in keys:
                granted = policy.allows_channel(*key) and not previous.allows_channel(*key)
                revoked = previous.permits_channel(*key) and not policy.permits_channel(*key)
                if granted or revoked:
                    self._grants[key] = self._grants.get(key, 0) + 1
            if self._since_snapshot[-1] != policy:
                self._since_snapshot.append(policy)
            self._running = {
                order: item for order, item in self._running.items() if policy.allows(item.message)
            }
            self._reserved &= self._running.keys()
            self._pending = [item for item in self._pending if policy.allows(item.message)]
            self._drop_overflow()
            self._local = [result for result in self._local if policy.allows(result.message)]
            for channel, scope in tuple(self._history):
                if not policy.allows_channel(channel, scope):
                    del self._history[channel, scope]

    def clear(self) -> None:
        with self._lock:
            self._forget_messages()

    def _forget_messages(self) -> None:
        self._pending.clear()
        self._local.clear()
        self._history.clear()
        self._running.clear()
        self._reserved.clear()
        self._clears += 1

    def connect(self, provider: TranslationProvider, service: ChatTranslator | None) -> None:
        with self._lock:
            replaced = self._services.pop(provider, None)
            if service is not None:
                self._services[provider] = service
            if replaced is not None and replaced is not service:
                self._hand_over(lambda channel, scope: self._policy.services.service_for(channel, scope) is provider)
                self._drop_overflow()

    def _hand_over(self, moved: Callable[[str, str | None], bool]) -> None:
        for key in self._grants:
            if moved(*key):
                self._grants[key] += 1
        for key in tuple(self._history):
            if moved(*key):
                del self._history[key]
        for order, item in tuple(self._running.items()):
            if moved(*channel_key(item.message)):
                del self._running[order]
                self._reserved.discard(order)
                self._queue(item)
        self._pending = [self._reassigned(item) if moved(*channel_key(item.message)) else item for item in self._pending]

    def _reassigned(self, item: PendingTranslation) -> PendingTranslation:
        service = self._policy.services.service_for(*channel_key(item.message))
        return replace(item, service=service or item.service, context=(), attempts=0)

    def _queue(self, item: PendingTranslation) -> None:
        insort(self._pending, item, key=lambda queued: queued.order)

    def _drop_overflow(self) -> None:
        for provider in TranslationProvider:
            queued = [item for item in self._pending if item.service is provider]
            for item in queued[:-QUEUE_LIMIT]:
                self._pending.remove(item)
                self._overflow += 1

    def receive(self, tab: ChatTab | None, messages: list[ChatMessage]) -> None:
        with self._lock:
            self._active_tab = tab
            if tab is None:
                self._reserved.clear()
                return
            if tab != self._last_tab:
                self._pending.clear()
                self._local.clear()
                self._history.clear()
                self._reserved.clear()
                self._running.clear()
                self._last_tab = tab
            since_snapshot = self._since_snapshot
            self._since_snapshot = [self._policy]
            for message in messages:
                if not message.text.strip() or not all(policy.allows(message) for policy in since_snapshot):
                    continue
                self._grants.setdefault(channel_key(message), 0)
                order = next(self._sequence)
                if message.own:
                    self._local.append(LiveTranslationResult(tab, message, TranslationResult(message.text), order))
                    continue
                context = self._remember(message)
                service = self._policy.services.service_for(*channel_key(message)) or TranslationProvider.OPENAI
                translation = lookup(message.text, self._policy.target)
                if translation is None and self._needs_no_request(message.text, service):
                    translation = TranslationResult(message.text)
                if translation is not None:
                    self._local.append(LiveTranslationResult(tab, message, translation, order))
                    continue
                self._pending.append(PendingTranslation(order, message, context, service, received_at=self._clock()))
                self._drop_overflow()

    def _needs_no_request(self, text: str, service: TranslationProvider) -> bool:
        return self._too_wordless(text, service) or needs_no_translation(text, self._policy.target)

    def _too_wordless(self, text: str, service: TranslationProvider) -> bool:
        return service in BROWSER_PROVIDERS and not any(character.isalpha() for character in text)

    def take_local(self) -> tuple[LiveTranslationResult, ...]:
        with self._lock:
            self._show_unsent_messages_as_written()
            results = tuple(self._local)
            self._local.clear()
            return results

    def _show_unsent_messages_as_written(self) -> None:
        unsent = [item for item in self._pending if self._stays_as_written(item)]
        if not unsent or self._last_tab is None:
            return
        for item in unsent:
            self._pending.remove(item)
            self._local.append(shown_as_written(self._last_tab, item.message, item.order))

    def _stays_as_written(self, item: PendingTranslation) -> bool:
        return self._waited_too_long(item) or self._too_wordless(item.message.text, item.service)

    def _waited_too_long(self, item: PendingTranslation) -> bool:
        return (item.service in BROWSER_PROVIDERS and item.message.channel in BUSY_CHANNELS
                and self._clock() - item.received_at >= BUSY_CHANNEL_WAIT)

    def _next_pending(self, provider: TranslationProvider) -> PendingTranslation | None:
        waiting = [item for item in self._pending if item.service is provider and not self._stays_as_written(item)]
        if not waiting:
            return None
        item = waiting[0]
        if provider in BROWSER_PROVIDERS:
            item = next((other for other in waiting if other.message.channel not in BUSY_CHANNELS), item)
        self._pending.remove(item)
        return item

    def _remember(self, message: ChatMessage) -> tuple[str, ...]:
        if message.channel in CONTEXT_FREE_CHANNELS:
            return ()
        if message.channel in SCOPED_CHANNELS and not message.channel_scope:
            return ()
        key = (message.channel, message.whisper_peer or message.channel_scope)
        history = self._history.setdefault(key, deque(maxlen=5))
        self._history.move_to_end(key)
        if len(self._history) > 128:
            self._history.popitem(last=False)
        context = tuple(history)
        history.append(message.text)
        return context

    def take(
        self, provider: TranslationProvider = TranslationProvider.OPENAI, *, expected_model_id: str | None = None,
    ) -> LiveTask | None:
        with self._lock:
            tab = self._active_tab
            policy = self._policy
            translator = self._services.get(provider)
            if translator is None or tab is None or (expected_model_id is not None and policy.model_id != expected_model_id):
                return None
            while (item := self._next_pending(provider)) is not None:
                if policy.allows(item.message):
                    self._running[item.order] = item
                    self._reserved.add(item.order)
                    return LiveTask(item, tab, policy, self._grants[channel_key(item.message)], self._clears, translator)
            return None

    def translate(self, task: LiveTask) -> LiveTranslationResult | None:
        item = task.item
        submitted = False

        def before_submit() -> None:
            nonlocal submitted
            with self._lock:
                if self._running.get(item.order) is not item:
                    raise SubmissionCancelled
                if not submitted and (item.order not in self._reserved or self._active_tab != task.tab):
                    raise SubmissionCancelled
                submitted = True
                self._reserved.discard(item.order)

        try:
            translation = task.translator.translate(TranslationRequest(
                Direction.LIVE, item.message.text, task.policy.style_prompt, task.policy.model_id, item.context,
                explain_terms=task.policy.explain_terms, target=task.policy.target,
            ), before_submit=before_submit)
        except SubmissionCancelled:
            return None
        return LiveTranslationResult(task.tab, item.message, translation, item.order)

    def finish(self, task: LiveTask, *, retry: bool = False) -> None:
        item = task.item
        with self._lock:
            if self._running.get(item.order) is not item:
                return
            del self._running[item.order]
            self._reserved.discard(item.order)
            if (retry and item.attempts + 1 < MAX_ATTEMPTS
                    and self._active_tab == task.tab and self._grants[channel_key(item.message)] == task.grant
                    and self._policy.allows(item.message)):
                self._queue(replace(item, attempts=item.attempts + 1))
                self._drop_overflow()

    def is_current(self, task: LiveTask) -> bool:
        with self._lock:
            return self._grants[channel_key(task.message)] == task.grant and self._clears == task.clears
