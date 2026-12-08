import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from threading import RLock, Thread
from time import monotonic
from urllib.parse import urlsplit

import httpx

from azerlator import chat_completions
from azerlator.api_errors import (
    OFFICIAL_PROVIDER,
    ModelListUnavailable,
    ModelUnavailable,
    QuotaExceeded,
    RateLimited,
    StreamInterrupted,
    check_status,
    raise_api_error,
    sse_events,
)
from azerlator.auth import APIError, validate_api_key
from azerlator.credentials import CredentialStore
from azerlator.diagnostics import register_secret
from azerlator.error_text import text as errors
from azerlator.reusing_transport import BEFORE_SUBMIT_EXTENSION
from azerlator.runtime import is_frozen
from azerlator.usage import Usage, usage_from

__all__ = [
    "API_URL",
    "InvalidBaseURL",
    "ModelListUnavailable",
    "ModelOption",
    "ModelUnavailable",
    "OpenAIClient",
    "QuotaExceeded",
    "RateLimited",
    "StreamInterrupted",
    "normalize_base_url",
    "provider_label",
]

API_URL = "https://api.openai.com/v1"
ENDING_THREAD = "azerlator-ending"
LONGEST_ENDING = 2.0
LUNA_MODEL = "gpt-6-luna"
MODEL_LABELS = {LUNA_MODEL: "GPT-6 Luna", "gpt-5-nano": "GPT-5 nano"}
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
MISSING_MODEL_LIST_STATUSES = frozenset({404, 405})
BAD_REQUEST = 400


class InvalidBaseURL(ValueError):
    pass


@dataclass(frozen=True)
class ModelOption:
    id: str
    label: str


def normalize_base_url(value: str) -> str:
    address = value.strip().rstrip("/")
    if not address or address == API_URL:
        return ""
    try:
        parts = urlsplit(address)
        host, _port = parts.hostname, parts.port
    except ValueError:
        raise InvalidBaseURL(errors.BASE_URL_NOT_HTTPS) from None
    if parts.username is not None or parts.password is not None:
        raise InvalidBaseURL(errors.BASE_URL_HAS_CREDENTIALS)
    secure = parts.scheme == "https" and bool(host)
    local = parts.scheme == "http" and host in LOCAL_HOSTS
    if not (secure or local) or parts.query or parts.fragment:
        raise InvalidBaseURL(errors.BASE_URL_NOT_HTTPS)
    return address


def provider_label(base_url: str) -> str:
    if not base_url:
        return OFFICIAL_PROVIDER
    return urlsplit(base_url).hostname or base_url


class OpenAIClient:
    def __init__(
        self,
        http: httpx.Client,
        *,
        api_key: str | None = None,
        credential_store: CredentialStore | None = None,
        base_url: str = "",
        on_usage: Callable[[Usage | None], None] | None = None,
    ):
        if api_key is None:
            api_key = os.getenv("OPENAI_API_KEY", "").strip() if not base_url and not is_frozen() else ""
            if not api_key and credential_store is not None:
                api_key = credential_store.load()
        self._api_key = validate_api_key(api_key)
        register_secret(self._api_key)
        self.base_url = base_url
        self.provider = provider_label(base_url)
        self._http = http
        request_hooks = self._http.event_hooks["request"]
        if _verify_submission not in request_hooks:
            request_hooks.append(_verify_submission)
        self._lock = RLock()
        self._models: tuple[ModelOption, ...] | None = None
        self._typed_model = False
        self._on_usage = on_usage
        self._asks_usage = True

    @property
    def _root(self) -> str:
        return self.base_url or API_URL

    def set_api_key(self, api_key: str) -> list[ModelOption]:
        key = validate_api_key(api_key)
        with self._lock:
            self._api_key = key
            return self.list_models()

    def list_models(self) -> list[ModelOption]:
        with self._lock:
            self._models = None
            self._typed_model = False
            try:
                response = self._http.get(
                    self._root + "/models", headers=_headers(self._api_key), auth=None, follow_redirects=False,
                )
            except httpx.RequestError:
                raise APIError(errors.CANNOT_CONNECT_MODELS.format(self.provider)) from None
            if self.base_url and response.status_code in MISSING_MODEL_LIST_STATUSES:
                self._typed_model = True
                raise ModelListUnavailable(
                    errors.NO_MODEL_LIST.format(self.provider), status_code=response.status_code,
                )
            check_status(response, self.provider)
            try:
                data = response.json()["data"]
                if not isinstance(data, list):
                    raise TypeError
                models = [model["id"] for model in data]
                if not all(isinstance(model_id, str) and model_id for model_id in models):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                if self.base_url:
                    self._typed_model = True
                    raise ModelListUnavailable(errors.MODEL_LIST_UNRECOGNIZED.format(self.provider)) from None
                raise APIError(errors.MODEL_LIST_INVALID.format(self.provider)) from None
            self._models = tuple(
                ModelOption(model_id, MODEL_LABELS.get(model_id, model_id)) for model_id in dict.fromkeys(models)
            )
            return list(self._models)

    @property
    def recommended_model(self) -> ModelOption | None:
        with self._lock:
            return next((model for model in self._models or () if model.id == LUNA_MODEL), None)

    def respond(
        self,
        model_id: str,
        *,
        instructions: str,
        input_text: str,
        output_format: dict,
        before_submit: Callable[[], None] | None = None,
    ) -> str:
        if not model_id:
            raise ModelUnavailable(errors.CHOOSE_AVAILABLE_MODEL)
        with self._lock:
            if self._models is None and not self._typed_model:
                try:
                    self.list_models()
                except ModelListUnavailable:
                    pass
            models = self._models
            if not self._typed_model and not any(model.id == model_id for model in models):
                raise ModelUnavailable(errors.MODEL_UNAVAILABLE)
            api_key = self._api_key

        try:
            if not self.base_url:
                payload = _responses_payload(model_id, instructions, input_text, output_format)
                return self._submit(API_URL + "/responses", payload, api_key, before_submit, _read_completed)
            url = self.base_url + "/chat/completions"
            if self._asks_usage:
                payload = chat_completions.request_payload(model_id, instructions, input_text)
                try:
                    return self._submit(url, payload, api_key, before_submit, chat_completions.read_reply,
                                        refusable=True)
                except _UsageOptionRefused:
                    pass
            payload = chat_completions.request_payload(model_id, instructions, input_text, include_usage=False)
            text = self._submit(url, payload, api_key, before_submit, chat_completions.read_reply)
            self._asks_usage = False
            return text
        except httpx.ReadTimeout:
            raise StreamInterrupted(errors.RESPONSE_TIMEOUT.format(self.provider)) from None
        except httpx.TimeoutException:
            raise StreamInterrupted(errors.REQUEST_TIMEOUT.format(self.provider)) from None
        except httpx.RequestError:
            raise StreamInterrupted(errors.CONNECTION_LOST.format(self.provider)) from None
        except ModelUnavailable:
            with self._lock:
                if self._api_key == api_key and self._models is models and models is not None:
                    self._models = tuple(model for model in models if model.id != model_id)
            raise

    def _submit(
        self, url: str, payload: dict, api_key: str, before_submit: Callable[[], None] | None,
        read: Callable[[httpx.Response, Iterator[str]], tuple[str, Usage | None]], *, refusable: bool = False,
    ) -> str:
        request = self._http.build_request(
            "POST", url, headers={**_headers(api_key), "Accept": "text/event-stream"}, json=payload,
        )
        if before_submit is not None:
            request.extensions[BEFORE_SUBMIT_EXTENSION] = before_submit
        response = self._http.send(request, stream=True, auth=None, follow_redirects=False)
        lines = response.iter_lines()
        try:
            if refusable and response.status_code == BAD_REQUEST:
                raise _UsageOptionRefused
            check_status(response, self.provider)
            usage = None
            try:
                text, usage = read(response, lines)
            finally:
                if self._on_usage is not None:
                    self._on_usage(usage)
            Thread(target=_read_ending, args=(response, lines), name=ENDING_THREAD, daemon=True).start()
        except BaseException:
            response.close()
            raise
        return text


class _UsageOptionRefused(Exception):
    pass


def _responses_payload(model_id: str, instructions: str, input_text: str, output_format: dict) -> dict:
    payload = {
        "model": model_id,
        "instructions": instructions,
        "input": [{"role": "user", "content": input_text}],
        "text": {"format": output_format},
        "store": False,
        "stream": True,
    }
    if model_id == LUNA_MODEL:
        payload["reasoning"] = {"effort": "low"}
    return payload


def _verify_submission(request: httpx.Request) -> None:
    before_submit = request.extensions.get(BEFORE_SUBMIT_EXTENSION)
    if before_submit is not None:
        before_submit()


def _read_ending(response: httpx.Response, lines: Iterator[str]) -> None:
    give_up_at = monotonic() + LONGEST_ENDING
    try:
        for _line in lines:
            if monotonic() >= give_up_at:
                return
    except (httpx.HTTPError, httpx.StreamError):
        return
    finally:
        response.close()


def _headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"}


def _read_completed(response: httpx.Response, lines: Iterator[str]) -> tuple[str, Usage | None]:
    request_id = response.headers.get("x-request-id")
    for event in sse_events(lines, OFFICIAL_PROVIDER):
        match event.get("type"):
            case "response.completed":
                completed = event.get("response")
                if not isinstance(completed, dict) or completed.get("status") != "completed":
                    break
                try:
                    return _final_text(completed["output"]), _completed_usage(completed)
                except (KeyError, TypeError, ValueError):
                    break
            case "response.failed":
                failed = event.get("response")
                error = failed.get("error") if isinstance(failed, dict) else None
                raise_api_error(error, request_id, OFFICIAL_PROVIDER)
            case "response.incomplete":
                break
            case "error":
                raise_api_error(event, request_id, OFFICIAL_PROVIDER)
    raise StreamInterrupted(errors.INCOMPLETE_RESULT.format("OpenAI"), request_id=request_id)


def _completed_usage(completed: dict) -> Usage | None:
    usage = completed.get("usage")
    if not isinstance(usage, dict):
        return None
    return usage_from(usage.get("input_tokens"), usage.get("output_tokens"))


def _final_text(output: object) -> str:
    if not isinstance(output, list):
        raise TypeError
    messages = [item for item in output if item["type"] == "message"]
    if not messages:
        return ""
    if len(messages) != 1:
        raise ValueError
    message = messages[0]
    if message.get("role") != "assistant" or message.get("status") != "completed":
        raise ValueError
    parts = message["content"]
    if not isinstance(parts, list):
        raise TypeError
    if any(part["type"] != "output_text" for part in parts):
        return ""
    return "".join(part["text"] for part in parts)
