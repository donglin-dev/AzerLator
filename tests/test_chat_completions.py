import json
import unittest

import httpx

from azerlingo import chat_completions
from azerlingo.auth import APIKeyRejected
from azerlingo.openai_client import QuotaExceeded, RateLimited, StreamInterrupted
from azerlingo.usage import Usage

ENDPOINT = "https://api.deepseek.com/v1/chat/completions"


def usage_chunk(prompt_tokens, completion_tokens):
    return {"choices": [], "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}}


class BrokenAfter(httpx.SyncByteStream):
    def __init__(self, *chunks):
        self._content = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks).encode()

    def __iter__(self):
        yield self._content
        raise httpx.ReadTimeout("timeout")


def stream(*chunks, done=True):
    lines = [f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n" for chunk in chunks]
    if done:
        lines.append("data: [DONE]\n\n")
    return httpx.Response(
        200,
        headers={"Content-Type": "text/event-stream"},
        content="".join(lines).encode(),
        request=httpx.Request("POST", "https://api.deepseek.com/v1/chat/completions"),
    )


def delta(content=None, finish_reason=None, **extra):
    change = {**extra, **({} if content is None else {"content": content})}
    return {"choices": [{"index": 0, "delta": change, "finish_reason": finish_reason}]}


class ChatCompletionsTests(unittest.TestCase):
    def test_request_payload_uses_messages_and_json_object(self):
        self.assertEqual(chat_completions.request_payload("deepseek-chat", "Translate.", '{"current_message":"hi"}'), {
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": "Translate."},
                {"role": "user", "content": '{"current_message":"hi"}'},
            ],
            "response_format": {"type": "json_object"},
            "stream": True,
            "stream_options": {"include_usage": True},
        })

    def test_request_payload_can_leave_out_the_usage_option(self):
        payload = chat_completions.request_payload("deepseek-chat", "Translate.", "{}", include_usage=False)
        self.assertNotIn("stream_options", payload)
        self.assertIs(payload["stream"], True)

    def test_reads_streamed_content_until_stop(self):
        response = stream(delta('{"text":'), delta('"收到"'), delta(',"term_explanation":null}'),
                          delta(finish_reason="stop"))
        self.assertEqual(chat_completions.read_reply(response)[0], '{"text":"收到","term_explanation":null}')

    def test_stop_without_done_marker_is_complete(self):
        response = stream(delta('{"text":"收到"}', finish_reason="stop"), done=False)
        self.assertEqual(chat_completions.read_reply(response)[0], '{"text":"收到"}')

    def test_empty_finish_reason_is_not_finished(self):
        response = stream(delta('{"text":', finish_reason=""), delta('"收到"}', finish_reason=""),
                          delta(finish_reason="stop"))
        self.assertEqual(chat_completions.read_reply(response)[0], '{"text":"收到"}')

    def test_requires_stop_finish_reason(self):
        for chunks in [
            (delta('{"text":"半'), delta(finish_reason="length")),
            (delta('{"text":"收到"}'),),
        ]:
            with self.subTest(chunks=chunks), self.assertRaises(StreamInterrupted) as failure:
                chat_completions.read_reply(stream(*chunks))
            self.assertIn("api.deepseek.com", str(failure.exception))

    def test_ignores_reasoning_content_and_empty_choices(self):
        response = stream(
            {"choices": []},
            delta(reasoning_content="思考过程"),
            delta('{"text":"收到"}', reasoning_content=None),
            {"choices": [], "usage": {"total_tokens": 9}},
            delta(finish_reason="stop"),
        )
        self.assertEqual(chat_completions.read_reply(response)[0], '{"text":"收到"}')

    def test_stream_error_object_is_raised(self):
        for error, expected in [
            ({"code": "invalid_api_key", "message": "bad key"}, APIKeyRejected),
            ({"code": "insufficient_quota"}, QuotaExceeded),
            ({"code": "rate_limit_exceeded"}, RateLimited),
        ]:
            with self.subTest(error=error), self.assertRaises(expected) as failure:
                chat_completions.read_reply(stream(delta('{"text":'), {"error": error}))
            self.assertNotIn("OpenAI", str(failure.exception))

    def test_malformed_chunk_is_interrupted(self):
        response = httpx.Response(
            200, content=b"data: {not json}\n\n",
            request=httpx.Request("POST", "https://api.deepseek.com/v1/chat/completions"),
        )
        with self.assertRaises(StreamInterrupted):
            chat_completions.read_reply(response)

    def test_reads_usage_sent_after_stop(self):
        response = stream(delta('{"text":"收到"}'), delta(finish_reason="stop"), usage_chunk(310, 12))
        self.assertEqual(chat_completions.read_reply(response), ('{"text":"收到"}', Usage(310, 12)))

    def test_reads_usage_sent_with_or_before_stop(self):
        with_stop = {**delta(finish_reason="stop"), "usage": {"prompt_tokens": 5, "completion_tokens": 2}}
        self.assertEqual(chat_completions.read_reply(stream(delta("{}"), with_stop))[1], Usage(5, 2))
        before_stop = {**delta("{}"), "usage": {"prompt_tokens": 7, "completion_tokens": 1}}
        self.assertEqual(chat_completions.read_reply(stream(before_stop, delta(finish_reason="stop")))[1], Usage(7, 1))

    def test_missing_or_invalid_usage_is_none(self):
        for last in [
            None,
            {"choices": [], "usage": None},
            {"choices": [], "usage": {"prompt_tokens": 5}},
            usage_chunk(-1, 2),
            usage_chunk(1.5, 2),
            usage_chunk(True, 2),
        ]:
            chunks = [delta("{}"), delta(finish_reason="stop"), *([] if last is None else [last])]
            with self.subTest(last=last):
                self.assertEqual(chat_completions.read_reply(stream(*chunks)), ("{}", None))

    def test_stream_breaking_after_stop_keeps_the_text(self):
        response = httpx.Response(
            200, stream=BrokenAfter(delta("{}"), delta(finish_reason="stop")), request=httpx.Request("POST", ENDPOINT),
        )
        self.assertEqual(chat_completions.read_reply(response), ("{}", None))

    def test_malformed_event_after_stop_keeps_the_text(self):
        content = f"data: {json.dumps(delta('{}', finish_reason='stop'))}\n\ndata: {{oops}}\n\n".encode()
        response = httpx.Response(200, content=content, request=httpx.Request("POST", ENDPOINT))
        self.assertEqual(chat_completions.read_reply(response), ("{}", None))
