from bisect import insort
from collections import OrderedDict, deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from itertools import count
from threading import Lock
from time import monotonic
from typing import Protocol

from azerlator.abbreviations import lookup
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

MAX_ATTEMPTS = 3
QUEUE_LIMIT = 128
LONGEST_REQUESTED_WAIT = 60.0
BACKOFF_STEPS = (1.0, 2.0, 4.0, 8.0, 16.0, 30.0)
CONTEXT_FREE_CHANNELS = frozenset({"bnet_whisper", "community", "trade"})
BUSY_CHANNELS = frozenset({"general", "trade", "channel"})
BUSY_CHANNEL_WAIT = 15.0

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
    urgent_first: bool = False

    def allows_channel(self, channel: str, scope: str | None = None) -> bool:
        return self.enabled and bool(self.model_id.strip()) and self._selects(channel, scope)

    def permits_channel(self, channel: str, scope: str | None = None) -> bool:
        return replace(self, enabled=True).allows_channel(channel, scope)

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
    attempts: int = 0
    received_at: float = 0.0


@dataclass(frozen=True)
class LiveTask:
    item: PendingTranslation
    tab: ChatTab
    policy: LiveTranslationPolicy
    grant: int
    clears: int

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
        self, service: ChatTranslator | None, *, sequence: Iterator[int] | None = None,
        clock: Callable[[], float] = monotonic,
    ):
        self._service = service
        self._clock = clock
        self._sequence = sequence if sequence is not None else count(1)
        self._lock = Lock()
        self._policy = LiveTranslationPolicy()
        self._grants: dict[ChannelKey, int] = {(channel, None): 0 for channel in CHANNELS}
        self._since_snapshot: list[LiveTranslationPolicy] = [self._policy]
        self._last_tab: ChatTab | None = None
        self._active_tab: ChatTab | None = None
        self._pending: deque[PendingTranslation] = deque(maxlen=QUEUE_LIMIT)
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
            keys = self._grants.keys() | policy.channel_names | previous.channel_names
            for key in keys:
                granted = policy.allows_channel(*key) and not previous.allows_channel(*key)
                revoked = previous.permits_channel(*key) and not policy.permits_channel(*key)
                if granted or revoked:
                    self._grants[key] = self._grants.get(key, 0) + 1
            self._policy = policy
            if self._since_snapshot[-1] != policy:
                self._since_snapshot.append(policy)
            self._running = {
                order: item for order, item in self._running.items() if policy.allows(item.message)
            }
            self._reserved &= self._running.keys()
            self._pending = deque(
                (item for item in self._pending if policy.allows(item.message)), maxlen=QUEUE_LIMIT,
            )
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

    def successor(self, service: ChatTranslator | None) -> LiveTranslation:
        following = LiveTranslation(service, sequence=self._sequence, clock=self._clock)
        with self._lock:
            following._policy = self._policy
            following._grants = dict(self._grants)
            following._since_snapshot = list(self._since_snapshot)
            following._last_tab = self._last_tab
            following._active_tab = self._active_tab
            following._local = list(self._local)
            following._history = OrderedDict((key, deque(kept, kept.maxlen)) for key, kept in self._history.items())
            unanswered = sorted((*self._running.values(), *self._pending), key=lambda item: item.order)
            following._pending.extend(replace(item, attempts=0) for item in unanswered)
            self._forget_messages()
        return following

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
                translation = lookup(message.text, self._policy.target)
                if translation is None and self._needs_no_request(message.text):
                    translation = TranslationResult(message.text)
                if translation is not None:
                    self._local.append(LiveTranslationResult(tab, message, translation, order))
                    continue
                if len(self._pending) == QUEUE_LIMIT:
                    self._overflow += 1
                self._pending.append(PendingTranslation(order, message, context, received_at=self._clock()))

    def _needs_no_request(self, text: str) -> bool:
        return self._too_wordless(text) or needs_no_translation(text, self._policy.target)

    def _too_wordless(self, text: str) -> bool:
        return self._policy.urgent_first and not any(character.isalpha() for character in text)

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
        return self._waited_too_long(item) or self._too_wordless(item.message.text)

    def _waited_too_long(self, item: PendingTranslation) -> bool:
        return (self._policy.urgent_first and item.message.channel in BUSY_CHANNELS
                and self._clock() - item.received_at >= BUSY_CHANNEL_WAIT)

    def _next_pending(self) -> PendingTranslation | None:
        waiting = [item for item in self._pending if not self._stays_as_written(item)]
        if not waiting:
            return None
        item = waiting[0]
        if self._policy.urgent_first:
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

    def take(self, *, expected_model_id: str | None = None) -> LiveTask | None:
        with self._lock:
            tab = self._active_tab
            policy = self._policy
            if self._service is None or tab is None or (expected_model_id is not None and policy.model_id != expected_model_id):
                return None
            while (item := self._next_pending()) is not None:
                if policy.allows(item.message):
                    self._running[item.order] = item
                    self._reserved.add(item.order)
                    return LiveTask(item, tab, policy, self._grants[channel_key(item.message)], self._clears)
            return None

    def translate(self, task: LiveTask) -> LiveTranslationResult | None:
        item = task.item

        def before_submit() -> None:
            with self._lock:
                if item.order not in self._reserved or self._active_tab != task.tab:
                    raise SubmissionCancelled
                self._reserved.discard(item.order)

        try:
            translation = self._service.translate(TranslationRequest(
                Direction.LIVE, item.message.text, task.policy.style_prompt, task.policy.model_id, item.context,
                explain_terms=task.policy.explain_terms, target=task.policy.target,
            ), before_submit=before_submit)
        except SubmissionCancelled:
            return None
        return LiveTranslationResult(task.tab, item.message, translation, item.order)

    def finish(self, task: LiveTask, *, retry: bool = False) -> None:
        item = task.item
        with self._lock:
            running = self._running.pop(item.order, None)
            self._reserved.discard(item.order)
            if (retry and running is not None and item.attempts + 1 < MAX_ATTEMPTS
                    and self._active_tab == task.tab and self._grants[channel_key(item.message)] == task.grant
                    and self._policy.allows(item.message)):
                if len(self._pending) == QUEUE_LIMIT:
                    self._overflow += 1
                    return
                insort(self._pending, replace(item, attempts=item.attempts + 1), key=lambda queued: queued.order)

    def is_current(self, task: LiveTask) -> bool:
        with self._lock:
            return self._grants[channel_key(task.message)] == task.grant and self._clears == task.clears
