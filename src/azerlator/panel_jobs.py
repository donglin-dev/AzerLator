import logging
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from threading import Event
from time import monotonic

import httpx

from azerlator.auth import APIError
from azerlator.browser_translation import BrowserTranslationService
from azerlator.credentials import CredentialStore
from azerlator.diagnostics import channel_label
from azerlator.history import HistoryRecorder
from azerlator.live_translation import (
    ChatTranslator,
    LiveTask,
    LiveTranslation,
    LiveTranslationResult,
    RateLimitHold,
    SubmissionCancelled,
)
from azerlator.openai_client import (
    ModelListUnavailable,
    ModelOption,
    ModelUnavailable,
    OpenAIClient,
    RateLimited,
)
from azerlator.panel_state import PAUSING_ERRORS, PanelState
from azerlator.panel_text import text
from azerlator.translation import (
    TranslationRequest,
    TranslationResult,
    TranslationService,
)
from azerlator.translation_provider import BROWSER_PROVIDERS, TranslationProvider
from azerlator.usage import UsageLedger

MAX_TRANSLATIONS = 3
MAX_BROWSER_TRANSLATIONS = 1
MODEL_LOADS = 1
ABANDONED_REPLIES = 1
MAX_WORKERS = MAX_TRANSLATIONS + MAX_BROWSER_TRANSLATIONS * len(BROWSER_PROVIDERS) + MODEL_LOADS + ABANDONED_REPLIES
BROWSER_INTERVAL = 1.0
OPENAI = TranslationProvider.OPENAI

logger = logging.getLogger("azerlator.panel")


@dataclass(frozen=True)
class ReplyJob:
    future: Future[TranslationResult]
    request: TranslationRequest
    provider: TranslationProvider
    translator: ChatTranslator
    sent_at: float
    dropped: Event


class TranslationJobs:
    def __init__(
        self, http: httpx.Client, credentials: CredentialStore, state: PanelState,
        persist: Callable[..., bool], *,
        on_reply_completed: Callable[[], None],
        usage: UsageLedger,
        history: HistoryRecorder | None = None,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self.state = state
        self._http = http
        self._credentials = credentials
        self._persist = persist
        self._on_reply_completed = on_reply_completed
        self.usage = usage
        self._history = history
        self._clock = clock
        self._next_browser_start = dict.fromkeys(BROWSER_PROVIDERS, float("-inf"))
        self.executor = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="azerlator")
        self.services: dict[TranslationProvider, ChatTranslator] = {
            provider: BrowserTranslationService(http, provider) for provider in BROWSER_PROVIDERS
        }
        self.live = LiveTranslation(self.services, clock=clock)
        self._translating = state.translating()
        self._settling = False
        self._hold = RateLimitHold()
        self.live_jobs: dict[Future[LiveTranslationResult | None], tuple[LiveTask, float]] = {}
        self.model_job: Future[tuple[OpenAIClient, list[ModelOption] | None, str]] | None = None
        self.reply_job: ReplyJob | None = None
        self.pending_reply: TranslationRequest | None = None
        self.models: dict[str, ModelOption] = {}
        self.typed_model = False
        self.model_error = ""
        self._asked_by_player = False

    def connected(self, provider: TranslationProvider) -> bool:
        return provider in self.services

    def loading(self, provider: TranslationProvider | None) -> bool:
        return provider is OPENAI and self.model_job is not None

    def prepared(self, provider: TranslationProvider | None) -> bool:
        if provider is None or not self.connected(provider):
            return False
        model_id = self.state.settings.model_id
        if provider is not OPENAI or self.typed_model:
            return provider is not OPENAI or bool(model_id)
        return model_id in {option.id for option in self.models.values()}

    def ready(self) -> bool:
        return self.prepared(self.state.provider)

    def unready(self) -> frozenset[TranslationProvider]:
        return frozenset() if self.prepared(OPENAI) or self.loading(OPENAI) else frozenset({OPENAI})

    def unstopped(self) -> frozenset[TranslationProvider]:
        return self.state.translating().keys() - self.state.stops.keys() - self.unready()

    def usable(self, provider: TranslationProvider) -> bool:
        return (self.prepared(provider) and not self.loading(provider)
                and provider not in self.state.stops.keys() | self.state.over_limit)

    def can_start_live(self) -> bool:
        return any(not self.loading(provider) for provider in self.unstopped())

    def running(self) -> bool:
        return self.state.live_enabled and bool(self.unstopped() - self.state.over_limit)

    def replying(self) -> bool:
        return self.pending_reply is not None or self.reply_job is not None

    def free_slots(self, provider: TranslationProvider = OPENAI) -> int:
        slots = MAX_TRANSLATIONS if provider is OPENAI else MAX_BROWSER_TRANSLATIONS
        replying = self.reply_job is not None and self.reply_job.provider is provider
        return slots - sum(task.service is provider for task, _sent_at in self.live_jobs.values()) - replying

    def _may_start(self, provider: TranslationProvider) -> bool:
        if self.free_slots(provider) <= 0:
            return False
        return self._hold.ready() if provider is OPENAI else self._clock() >= self._next_browser_start[provider]

    def _note_start(self, provider: TranslationProvider) -> None:
        if provider is not OPENAI:
            self._next_browser_start[provider] = self._clock() + BROWSER_INTERVAL

    def connect(self, service: ChatTranslator | None) -> None:
        self.services.pop(OPENAI, None)
        if self.reply_job is not None and self.reply_job.provider is OPENAI:
            self.reply_job.dropped.set()
        if service is not None:
            self.services[OPENAI] = service
        self.live.connect(OPENAI, service)

    def drop_reply(self) -> None:
        if self.reply_job is not None:
            self.reply_job.dropped.set()
            self.reply_job.future.cancel()
        self.reply_job = None
        self.pending_reply = None

    @contextmanager
    def settled_together(self) -> Iterator[None]:
        self._settling = True
        try:
            yield
        finally:
            self._settling = False
            self.apply_policy()

    def apply_policy(self) -> None:
        if self._settling:
            return
        self._recall_dismissed_notices()
        self.live.configure(self.state.live_policy(unready=self.unready()))

    def _recall_dismissed_notices(self) -> None:
        before, self._translating = self._translating, self.state.translating()
        added = {provider for provider, channels in self._translating.items() if channels - before.get(provider, frozenset())}
        self.state.dismissed -= added
        if not self.unstopped() - self.state.over_limit:
            self.state.dismissed.clear()

    def clear_live(self) -> None:
        self.live.clear()

    def request_models(self, base_url: str, new_key: str, *, by_player: bool = True) -> None:
        self.model_error = ""
        self._asked_by_player = by_player
        self.state.dismissed.discard(OPENAI)
        self.model_job = self.executor.submit(self._load_models, base_url, new_key)
        self.apply_policy()

    def _load_models(self, base_url: str, new_key: str) -> tuple[OpenAIClient, list[ModelOption] | None, str]:
        try:
            key = new_key or self._credentials.load()
        except (OSError, ValueError):
            raise APIError(text.KEY_UNREADABLE) from None
        client = OpenAIClient(self._http, api_key=key, base_url=base_url, on_usage=self.usage.record)
        try:
            models = client.list_models()
        except ModelListUnavailable:
            models = None
        return client, models, new_key

    def accept_models(self, client: OpenAIClient, models: list[ModelOption] | None, new_key: str = "") -> None:
        previous = self.state.settings
        if client.base_url != previous.api_base_url and not self._persist(
            api_base_url=client.base_url, model_id=previous.available_model(models or []),
        ):
            self.model_error = self.state.error
            return
        if new_key:
            try:
                self._credentials.save(new_key)
            except OSError:
                if self.state.settings != previous:
                    self._persist(api_base_url=previous.api_base_url, model_id=previous.model_id)
                self.state.record_error(APIError(text.KEY_UNSAVED))
                self.model_error = text.KEY_UNSAVED
                return
        self.typed_model = models is None
        models = models or []
        self.models = {model_label(option): option for option in models}
        selected = self.state.settings.model_id if self.typed_model else self.state.settings.available_model(models)
        self.connect(TranslationService(client))
        self.state.resume(OPENAI)
        if self.typed_model:
            return
        if not models:
            self._report_model(text.NO_MODEL_FOR_KEY)
        elif self.state.settings.model_id and not selected:
            self._report_model(text.SAVED_MODEL_MISSING)

    def _report_model(self, problem: str) -> None:
        self.model_error = problem
        self.state.record_error(ModelUnavailable(problem), OPENAI)

    def queue_reply(self) -> bool:
        request = self.state.reply_request()
        if (not self.ready() or self.state.pause_reason or self.loading(self.state.provider)
                or self.replying() or not request.text):
            return False
        self.state.error = ""
        self.pending_reply = request
        return True

    def start_pending_reply(self) -> None:
        request, provider = self.pending_reply, self.state.provider
        if request is None or provider is None or not self._may_start(provider):
            return
        self.pending_reply = None
        if self.ready() and not self.state.pause_reason:
            request = replace(request, style_prompt=self.state.settings.style_prompt)
            translator = self.services[provider]
            dropped = Event()

            def before_submit() -> None:
                if dropped.is_set():
                    raise SubmissionCancelled

            self._note_start(provider)
            future = self.executor.submit(translator.translate, request, before_submit=before_submit)
            self.reply_job = ReplyJob(future, request, provider, translator, monotonic(), dropped)

    def start_live_translations(self, capture_available: bool) -> None:
        if not self.state.live_enabled or not capture_available:
            return
        for provider in TranslationProvider:
            if not self.loading(provider) and (self.pending_reply is None or provider is not self.state.provider):
                self._start_live_translations_of(provider)

    def _start_live_translations_of(self, provider: TranslationProvider) -> None:
        while self._may_start(provider):
            task = self.live.take(provider, expected_model_id=self.state.settings.model_id)
            if task is None:
                return
            self._note_start(provider)
            self.live_jobs[self.executor.submit(self.live.translate, task)] = (task, monotonic())

    def _running_jobs(self) -> list[Future]:
        reply = self.reply_job.future if self.reply_job is not None else None
        return [job for job in (*self.live_jobs, reply, self.model_job) if job is not None]

    def waiting(self) -> bool:
        return bool(self._running_jobs())

    def finished(self) -> bool:
        return any(job.done() for job in self._running_jobs())

    def collect_results(self) -> bool:
        transcript_changed = False
        for result in self.live.take_local():
            self._record_chat(result)
            transcript_changed = self.state.add_live_result(result, local=True) or transcript_changed
        for job in [job for job in self.live_jobs if job.done()]:
            transcript_changed = self._collect_live(job, *self.live_jobs.pop(job)) or transcript_changed
        if self.reply_job is not None and self.reply_job.future.done():
            reply, self.reply_job = self.reply_job, None
            self._collect_reply(reply)
        if self.model_job is not None and self.model_job.done():
            job, self.model_job = self.model_job, None
            self._collect_models(job)
        self.follow_usage()
        return transcript_changed

    def _collect_live(self, job: Future[LiveTranslationResult | None], task: LiveTask, sent_at: float) -> bool:
        error = job.exception()
        self.live.finish(task, retry=isinstance(error, RateLimited))
        result = self.get_result(
            job, task.service, task.translator, model_id=task.policy.model_id, sent_at=sent_at,
            channel=channel_label(task.message.channel, task.message.channel_scope, task.message.official),
            wanted=self.live.is_current(task),
        )
        failed = result is None and task.service in BROWSER_PROVIDERS and error is not None
        if failed:
            result = task.as_written()
        if result is None or not self.live.is_current(task):
            return False
        self._record_chat(result)
        return self.state.add_live_result(result, local=failed, provider=task.service)

    def _collect_reply(self, reply: ReplyJob) -> None:
        request = reply.request
        result = self.get_result(reply.future, reply.provider, reply.translator, model_id=request.model_id,
                                 sent_at=reply.sent_at)
        if result is None:
            return
        self.state.complete_reply(request, result, reply.provider)
        if self._history is not None:
            self._history.record_reply(request.text, result.text)
        self._on_reply_completed()

    def _collect_models(self, job: Future[tuple[OpenAIClient, list[ModelOption] | None, str]]) -> None:
        try:
            result = job.result()
        except (APIError, ValueError) as error:
            self._log_failure(error, None, None)
            self._fail_models(error)
        except Exception:
            logger.exception("Loading the models failed")
            self._fail_models(APIError(text.UNEXPECTED_ERROR))
        else:
            with self.settled_together():
                self.accept_models(*result)
        self.apply_policy()

    def _fail_models(self, error: Exception) -> None:
        self.connect(None)
        if self._asked_by_player or OPENAI in self.state.services.used():
            self.model_error = str(error)
        if isinstance(error, PAUSING_ERRORS):
            self.state.record_error(error, OPENAI)

    def follow_usage(self) -> None:
        self.usage.flush()
        reached = self.usage.limit_reached(self.state.settings.daily_token_limit)
        if reached == self.state.limit_reached:
            return
        self.state.limit_reached = reached
        self.state.dismissed.discard(OPENAI)
        logger.info("Today's token usage is %s the daily limit", "at" if reached else "below")
        self.apply_policy()

    def _record_chat(self, result: LiveTranslationResult) -> None:
        if self._history is not None:
            self._history.record_chat(result.message, result.translation.text)

    def get_result[T](
        self, job: Future[T], provider: TranslationProvider, translator: ChatTranslator, *, model_id: str,
        sent_at: float, channel: str | None = None, wanted: bool = True,
    ) -> T | None:
        try:
            result = job.result()
        except (APIError, ValueError) as error:
            self._log_failure(error, sent_at, channel)
            if self.services.get(provider) is translator:
                self._learn_from(error, provider, model_id, sent_at, live=channel is not None, wanted=wanted)
            return None
        except SubmissionCancelled:
            return None
        except Exception:
            logger.exception("A translation task failed")
            self.state.error = text.UNEXPECTED_ERROR
            return None
        if provider is OPENAI:
            self._hold.succeed(sent_at=sent_at)
        return result

    def _learn_from(
        self, error: Exception, provider: TranslationProvider, model_id: str, sent_at: float, *, live: bool, wanted: bool,
    ) -> None:
        if isinstance(error, RateLimited):
            self._hold.limit(error.retry_after, sent_at=sent_at)
        if isinstance(error, ModelUnavailable):
            self.models = {label: option for label, option in self.models.items() if option.id != model_id}
            if model_id != self.state.settings.model_id:
                return
        if wanted or isinstance(error, PAUSING_ERRORS):
            self.state.record_error(error, provider if live or isinstance(error, PAUSING_ERRORS) else None)
            self.apply_policy()

    def _log_failure(self, error: Exception, sent_at: float | None, channel: str | None) -> None:
        elapsed = "-" if sent_at is None else f"{monotonic() - sent_at:.2f}s"
        if isinstance(error, APIError):
            logger.warning("Request failed %s status=%s code=%s request_id=%s elapsed=%s channel=%s", type(error).__name__,
                           error.status_code, error.code, error.request_id, elapsed, channel or "-")
        else:
            logger.warning("Request failed %s elapsed=%s channel=%s", type(error).__name__, elapsed, channel or "-")
        if isinstance(error, RateLimited):
            logger.warning("Rate limited, waiting %s seconds", "not given" if error.retry_after is None else f"{error.retry_after:.1f}")

    def shutdown(self) -> None:
        self.drop_reply()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.usage.flush()


def model_label(option: ModelOption) -> str:
    return option.label if option.label == option.id else f"{option.label}  ({option.id})"
