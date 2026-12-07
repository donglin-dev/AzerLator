import json
from collections.abc import Iterator
from typing import Never

import httpx

from azerlator.auth import APIError, APIKeyRejected
from azerlator.error_text import text as errors

QUOTA_CODES = frozenset({
    "insufficient_quota",
    "billing_hard_limit_reached",
    "organization_spend_limit_exceeded",
    "project_spend_limit_exceeded",
    "organization_usage_limit_exceeded",
})
OFFICIAL_PROVIDER = "OpenAI"


class ModelUnavailable(APIError):
    pass


class ModelListUnavailable(APIError):
    pass


class QuotaExceeded(APIError):
    pass


class RateLimited(APIError):
    def __init__(self, message: str, *, retry_after: float | None = None, **details):
        super().__init__(message, **details)
        self.retry_after = retry_after


class StreamInterrupted(APIError):
    pass


class BrowserRefused(APIError):
    pass


class BrowserEndpointChanged(APIError):
    pass


BROWSER_PAUSES = (BrowserRefused, BrowserEndpointChanged)


def check_status(response: httpx.Response, provider: str) -> None:
    if response.is_success:
        return
    response.read()
    try:
        payload = response.json()
    except ValueError:
        payload = None
    error = payload.get("error") if isinstance(payload, dict) else None
    raise_api_error(
        error, response.headers.get("x-request-id"), provider, response.status_code, retry_after(response.headers),
    )


def retry_after(headers: httpx.Headers) -> float | None:
    for name, scale in (("retry-after-ms", 1000), ("retry-after", 1)):
        try:
            return float(headers[name]) / scale
        except (KeyError, ValueError):
            continue
    return None


def raise_api_error(
    error: object, request_id: str | None, provider: str, status: int | None = None,
    delay: float | None = None,
) -> Never:
    code = error.get("code") if isinstance(error, dict) else None
    code = code if isinstance(code, str) else None
    details = {"status_code": status, "code": code, "request_id": request_id}
    if status == 401 or code in {"invalid_api_key", "insufficient_permissions"}:
        if provider == OFFICIAL_PROVIDER:
            raise APIKeyRejected(errors.KEY_REJECTED_OPENAI, **details)
        raise APIKeyRejected(errors.KEY_REJECTED.format(provider), **details)
    if status == 402 or code in QUOTA_CODES:
        raise QuotaExceeded(errors.QUOTA_EXCEEDED.format(provider), **details)
    if status == 429 or code in {"rate_limit_exceeded", "slow_down"}:
        raise RateLimited(errors.RATE_LIMITED.format(provider), retry_after=delay, **details)
    if code == "model_not_found":
        raise ModelUnavailable(errors.MODEL_UNAVAILABLE_REFRESH, **details)
    raise APIError(errors.REQUEST_FAILED.format(provider), **details)


def sse_events(response: httpx.Response, provider: str) -> Iterator[dict]:
    data = []
    for line in response.iter_lines():
        if line.startswith("data:"):
            data.append(line[5:].removeprefix(" "))
        elif not line and data:
            content = "\n".join(data)
            data.clear()
            if content == "[DONE]":
                return
            try:
                event = json.loads(content)
                if not isinstance(event, dict):
                    raise TypeError
            except (TypeError, ValueError):
                raise StreamInterrupted(errors.INVALID_STREAM_EVENT.format(provider)) from None
            yield event
