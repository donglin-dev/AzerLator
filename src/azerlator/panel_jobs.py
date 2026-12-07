import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from itertools import count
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
)
from azerlator.openai_client import (
    ModelListUnavailable,
    ModelOption,
    ModelUnavailable,
    OpenAIClient,
    RateLimited,
)
from azerlator.panel_state import PanelState
from azerlator.panel_text import text
from azerlator.translation import (
    TranslationRequest,
    TranslationResult,
    TranslationService,
)
from azerlator.translation_provider import TranslationProvider
from azerlator.usage import UsageLedger

MAX_TRANSLATIONS = 3
MAX_BROWSER_TRANSLATIONS = 1
BROWSER_INTERVAL = 1.0

logger = logging.getLogger("azerlator.panel")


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
        self._next_browser_start = float("-inf")
        self.executor = ThreadPoolExecutor(max_workers=MAX_TRANSLATIONS + 1, thread_name_prefix="azerlator")
        self.live: LiveTranslation | None = None
        self.service: ChatTranslator | None = None
        self._sequence = count(1)
        self._hold = RateLimitHold()
        self.live_jobs: dict[Future[LiveTranslationResult | None], tuple[LiveTranslation, LiveTask, float]] = {}
        self.model_job: Future[tuple[OpenAIClient, list[ModelOption] | None, str]] | None = None
        self.reply_job: tuple[Future[TranslationResult], TranslationRequest, float] | None = None
        self.pending_reply: TranslationRequest | None = None
        self.models: dict[str, ModelOption] = {}
        self.typed_model = False
        self.model_error = ""

    def ready(self) -> bool:
        if self.state.uses_browser:
            return self.service is not None
        model_id = self.state.settings.model_id
        return self.service is not None and (
            bool(model_id) if self.typed_model else model_id in {option.id for option in self.models.values()}
        )

    def can_start_live(self) -> bool:
        return self.ready() and not self.state.pause_reason and self.model_job is None

    def replying(self) -> bool:
        return self.pending_reply is not None or self.reply_job is not None

    def free_slots(self) -> int:
        slots = MAX_BROWSER_TRANSLATIONS if self.state.uses_browser else MAX_TRANSLATIONS
        return slots - len(self.live_jobs) - (self.reply_job is not None)

    def _may_start(self) -> bool:
        if self.free_slots() <= 0:
            return False
        return self._clock() >= self._next_browser_start if self.state.uses_browser else self._hold.ready()

    def _note_start(self) -> None:
        if self.state.uses_browser:
            self._next_browser_start = self._clock() + BROWSER_INTERVAL

    def use_browser(self, provider: TranslationProvider) -> None:
        self._connect(BrowserTranslationService(self._http, provider))

    def _connect(self, service: ChatTranslator) -> None:
        self.service = service
        if self.live is None:
            self.live = LiveTranslation(service, sequence=self._sequence, clock=self._clock)
        else:
            self.live = self.live.successor(service)
        self.apply_policy()

    def disconnect(self) -> None:
        if self.live is not None:
            self.live = self.live.successor(None)
        if self.reply_job is not None:
            self.reply_job[0].cancel()
        self.service = None
        self.live_jobs.clear()
        self.reply_job = None
        self.pending_reply = None
        self.model_job = None
        self.models = {}
        self.typed_model = False
        self.model_error = ""
        self.state.carry_live_over()
        self.state.resume()

    def settle_live(self) -> None:
        if self.state.live_awaits_service and self.model_job is None:
            if self.can_start_live():
                self.state.switch_live(True)
            else:
                self.state.live_enabled = False
        self.apply_policy()

    def apply_policy(self) -> None:
        if self.live is not None:
            self.live.configure(self.state.live_policy())

    def clear_live(self) -> None:
        if self.live is not None:
            self.live.clear()

    def request_models(self, base_url: str, new_key: str) -> None:
        if not self.state.live_awaits_service:
            self.state.live_enabled = False
        self.model_error = ""
        self.apply_policy()
        self.model_job = self.executor.submit(self._load_models, base_url, new_key)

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
            return
        if new_key:
            try:
                self._credentials.save(new_key)
            except OSError:
                if self.state.settings != previous:
                    self._persist(api_base_url=previous.api_base_url, model_id=previous.model_id)
                self.state.record_error(APIError(text.KEY_UNSAVED))
                return
        self.typed_model = models is None
        models = models or []
        self.models = {model_label(option): option for option in models}
        selected = self.state.settings.model_id if self.typed_model else self.state.settings.available_model(models)
        self._connect(TranslationService(client))
        self.state.resume()
        if self.typed_model:
            return
        if not models:
            self.state.record_error(ModelUnavailable(text.NO_MODEL_FOR_KEY))
        elif self.state.settings.model_id and not selected:
            self.state.record_error(ModelUnavailable(text.SAVED_MODEL_MISSING))

    def queue_reply(self) -> bool:
        request = self.state.reply_request()
        if (self.service is None or not self.ready() or self.state.pause_reason
                or self.model_job is not None or self.reply_job is not None
                or self.pending_reply is not None or not request.text):
            return False
        self.state.error = ""
        self.pending_reply = request
        return True

    def start_pending_reply(self) -> None:
        request = self.pending_reply
        if request is None or not self._may_start():
            return
        self.pending_reply = None
        if self.service is not None and self.ready() and not self.state.pause_reason:
            request = replace(request, style_prompt=self.state.settings.style_prompt)
            self._note_start()
            self.reply_job = (self.executor.submit(self.service.translate, request), request, monotonic())

    def start_live_translations(self, capture_available: bool) -> None:
        live = self.live
        if (live is None or not self.state.live_enabled or not capture_available
                or self.model_job is not None or self.pending_reply is not None):
            return
        while self._may_start():
            task = live.take(expected_model_id=self.state.active_model_id)
            if task is None:
                return
            self._note_start()
            self.live_jobs[self.executor.submit(live.translate, task)] = (live, task, monotonic())

    def collect_results(self) -> bool:
        transcript_changed = False
        if self.live is not None:
            for result in self.live.take_local():
                self._record_chat(result)
                transcript_changed = self.state.add_live_result(result, local=True) or transcript_changed
        for job in [job for job in self.live_jobs if job.done()]:
            live, task, sent_at = self.live_jobs.pop(job)
            live.finish(task, retry=isinstance(job.exception(), RateLimited))
            result = self.get_result(job, model_id=task.policy.model_id, sent_at=sent_at,
                                     channel=channel_label(task.message.channel, task.message.channel_scope,
                                                           task.message.official))
            failed = result is None and task.policy.urgent_first and job.exception() is not None
            if failed:
                result = task.as_written()
            if result is not None and live is self.live and live.is_current(task):
                self._record_chat(result)
                transcript_changed = self.state.add_live_result(result, local=failed) or transcript_changed
        if self.reply_job is not None and self.reply_job[0].done():
            (job, request, sent_at), self.reply_job = self.reply_job, None
            result = self.get_result(job, model_id=request.model_id, sent_at=sent_at)
            if result is not None:
                self.state.complete_reply(request, result)
                if self._history is not None:
                    self._history.record_reply(request.text, result.text)
                self._on_reply_completed()
        if self.model_job is not None and self.model_job.done():
            job, self.model_job = self.model_job, None
            result = self.get_result(job)
            if result is not None:
                self.accept_models(*result)
            self.model_error = self.state.error
            self.settle_live()
        self.follow_usage()
        return transcript_changed

    def follow_usage(self) -> None:
        self.usage.flush()
        reached = self.usage.limit_reached(self.state.settings.daily_token_limit)
        if reached == self.state.limit_reached:
            return
        self.state.limit_reached = reached
        logger.info("Today's token usage is %s the daily limit", "at" if reached else "below")
        self.apply_policy()

    def _record_chat(self, result: LiveTranslationResult) -> None:
        if self._history is not None:
            self._history.record_chat(result.message, result.translation.text)

    def get_result[T](self, job: Future[T], *, model_id: str = "", sent_at: float | None = None,
                      channel: str | None = None) -> T | None:
        try:
            result = job.result()
        except (APIError, ValueError) as error:
            self._log_failure(error, sent_at, channel)
            if isinstance(error, RateLimited):
                self._hold.limit(error.retry_after, sent_at=monotonic() if sent_at is None else sent_at)
            if isinstance(error, ModelUnavailable) and model_id:
                self.models = {label: option for label, option in self.models.items() if option.id != model_id}
                if model_id != self.state.settings.model_id:
                    return None
            self.state.record_error(error)
            self.apply_policy()
            return None
        except Exception:
            logger.exception("A translation task failed")
            self.state.error = text.UNEXPECTED_ERROR
            return None
        if sent_at is not None:
            self._hold.succeed(sent_at=sent_at)
        return result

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
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.usage.flush()


def model_label(option: ModelOption) -> str:
    return option.label if option.label == option.id else f"{option.label}  ({option.id})"
