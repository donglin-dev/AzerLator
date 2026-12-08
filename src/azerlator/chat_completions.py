from collections.abc import Iterator

import httpx

from azerlator.api_errors import StreamInterrupted, raise_api_error, sse_events
from azerlator.error_text import text as errors
from azerlator.usage import Usage, usage_from


def request_payload(model_id: str, instructions: str, input_text: str, *, include_usage: bool = True) -> dict:
    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": input_text},
        ],
        "response_format": {"type": "json_object"},
        "stream": True,
    }
    if include_usage:
        payload["stream_options"] = {"include_usage": True}
    return payload


def read_reply(response: httpx.Response, lines: Iterator[str] | None = None) -> tuple[str, Usage | None]:
    provider = response.request.url.host
    request_id = response.headers.get("x-request-id")
    events = sse_events(response.iter_lines() if lines is None else lines, provider)
    parts = []
    usage = None
    for chunk in events:
        if "error" in chunk:
            raise_api_error(chunk["error"], request_id, provider)
        usage = _chunk_usage(chunk) or usage
        choices = chunk.get("choices")
        if not isinstance(choices, list) or not choices:
            continue
        choice = choices[0]
        if not isinstance(choice, dict):
            break
        delta = choice.get("delta")
        content = delta.get("content") if isinstance(delta, dict) else None
        if isinstance(content, str):
            parts.append(content)
        finish_reason = choice.get("finish_reason")
        if finish_reason == "stop":
            return "".join(parts), usage or _usage_after_stop(events)
        if finish_reason:
            break
    raise StreamInterrupted(errors.INCOMPLETE_RESULT.format(provider), request_id=request_id)


def _usage_after_stop(events) -> Usage | None:
    try:
        for chunk in events:
            usage = _chunk_usage(chunk)
            if usage is not None:
                return usage
    except (httpx.HTTPError, StreamInterrupted):
        return None
    return None


def _chunk_usage(chunk: dict) -> Usage | None:
    usage = chunk.get("usage")
    if not isinstance(usage, dict):
        return None
    return usage_from(usage.get("prompt_tokens"), usage.get("completion_tokens"))
