import json
import os
import sys
import unittest
from unittest.mock import patch

import httpx

from azerlator.auth import APIError, APIKeyRejected, APIKeyRequired
from azerlator.openai_client import (
    InvalidBaseURL,
    ModelListUnavailable,
    ModelOption,
    ModelUnavailable,
    OpenAIClient,
    QuotaExceeded,
    RateLimited,
    StreamInterrupted,
    normalize_base_url,
    provider_label,
)
from azerlator.translation import (
    Direction,
    InvalidTranslation,
    TranslationRequest,
    TranslationService,
)
from azerlator.usage import Usage


def sse(*events):
    return httpx.Response(
        200,
        headers={"Content-Type": "text/event-stream; charset=utf-8"},
        content="".join(f"data: {json.dumps(event, ensure_ascii=False)}\r\n\r\n" for event in events).encode(),
    )


def completed(text):
    return {"type": "response.completed", "response": {
        "status": "completed",
        "output": [
            {"type": "reasoning"},
            {"type": "message", "role": "assistant", "status": "completed", "content": [
                {"type": "output_text", "text": text},
            ]},
        ],
    }}


class OpenAIClientTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.luna_available = True
        self.events = []
        self.response_error = None
        self.error_headers = {}
        self.http = self.enterContext(httpx.Client(transport=httpx.MockTransport(self.serve)))
        self.usages = []
        self.client = OpenAIClient(self.http, api_key="first-demo-key", on_usage=self.usages.append)
        self.service = TranslationService(self.client)

    def serve(self, request):
        credential = request.headers["Authorization"]
        self.requests.append((request.method, str(request.url), credential))
        if request.url.path == "/v1/models":
            models = [
                {"id": "gpt-5-nano", "object": "model", "created": 1, "owned_by": "openai"},
                {"id": "text-embedding-3-small", "object": "model", "created": 1, "owned_by": "openai"},
            ]
            if self.luna_available and credential == "Bearer first-demo-key":
                models.append(
                    {"id": "gpt-6-luna", "object": "model", "created": 1, "owned_by": "openai"},
                )
            return httpx.Response(200, json={"object": "list", "data": models})
        self.assertEqual(request.url.path, "/v1/responses")
        if self.response_error:
            status, body = self.response_error
            return httpx.Response(status, json=body, headers={"x-request-id": "demo-request", **self.error_headers})
        return sse(*self.events)

    def test_prefers_luna_only_when_listed(self):
        self.assertEqual(self.client.list_models(), [
            ModelOption("gpt-5-nano", "GPT-5 nano"),
            ModelOption("text-embedding-3-small", "text-embedding-3-small"),
            ModelOption("gpt-6-luna", "GPT-6 Luna"),
        ])
        self.assertEqual(self.client.recommended_model, ModelOption("gpt-6-luna", "GPT-6 Luna"))
        with self.assertRaises(ModelUnavailable):
            self.translate("")
        self.assertTrue(all(method == "GET" for method, _, _ in self.requests))
        self.luna_available = False
        self.assertNotIn("gpt-6-luna", [model.id for model in self.client.list_models()])
        self.assertIsNone(self.client.recommended_model)

    def test_official_catalog_lists_every_model(self):
        models = self.client.list_models()
        self.assertIn(ModelOption("text-embedding-3-small", "text-embedding-3-small"), models)
        self.assertIn(ModelOption("gpt-6-luna", "GPT-6 Luna"), models)
        self.assertEqual(self.client.recommended_model, ModelOption("gpt-6-luna", "GPT-6 Luna"))

    def test_normalize_base_url(self):
        for value, expected in [
            ("https://api.deepseek.com/v1/", "https://api.deepseek.com/v1"),
            ("  https://api.deepseek.com//  ", "https://api.deepseek.com"),
            ("https://api.openai.com/v1", ""),
            ("https://api.openai.com/v1/", ""),
            ("", ""),
            ("http://localhost:11434/v1", "http://localhost:11434/v1"),
            ("http://127.0.0.1:8000/v1", "http://127.0.0.1:8000/v1"),
            ("http://[::1]:8000/v1", "http://[::1]:8000/v1"),
        ]:
            with self.subTest(value=value):
                self.assertEqual(normalize_base_url(value), expected)
        for value in ["http://192.168.1.5/v1", "http://api.deepseek.com/v1", "ftp://x", "https://", "api.deepseek.com"]:
            with self.subTest(value=value), self.assertRaises(InvalidBaseURL) as failure:
                normalize_base_url(value)
            self.assertEqual(str(failure.exception), "接口地址须以 https:// 开头")

    def test_base_url_with_credentials_is_rejected(self):
        for value in ["https://user:secret@api.deepseek.com/v1", "https://user@api.deepseek.com/v1"]:
            with self.subTest(value=value), self.assertRaises(InvalidBaseURL) as failure:
                normalize_base_url(value)
            self.assertEqual(str(failure.exception), "接口地址不能包含用户名或密码")

    def test_provider_label(self):
        self.assertEqual(provider_label(""), "OpenAI")
        self.assertEqual(provider_label("https://api.deepseek.com/v1"), "api.deepseek.com")

    def test_uses_api_key_even_when_http_client_has_default_auth(self):
        self.events = [completed('{"text":"卡视野","term_explanation":null}')]
        with httpx.Client(
            auth=("demo-user", "demo-password"), transport=httpx.MockTransport(self.serve),
        ) as http:
            client = OpenAIClient(http, api_key="first-demo-key")
            client.list_models()
            service = TranslationService(client)
            self.assertEqual(
                service.translate(TranslationRequest(Direction.LIVE, "LoS", "", "gpt-5-nano")).text,
                "卡视野",
            )
        self.assertEqual([key for _, _, key in self.requests], ["Bearer first-demo-key"] * 2)

    def test_api_key_change_refreshes_model_list(self):
        self.client.list_models()
        self.events = [completed('{"text":"卡视野","term_explanation":null}')]
        self.assertEqual(self.translate("gpt-6-luna").text, "卡视野")
        self.assertNotIn("gpt-6-luna", [model.id for model in self.client.set_api_key("second-demo-key")])
        with self.assertRaises(ModelUnavailable):
            self.translate("gpt-6-luna")
        self.assertEqual(self.translate("gpt-5-nano").text, "卡视野")
        self.assertEqual(
            self.requests,
            [
                ("GET", "https://api.openai.com/v1/models", "Bearer first-demo-key"),
                ("POST", "https://api.openai.com/v1/responses", "Bearer first-demo-key"),
                ("GET", "https://api.openai.com/v1/models", "Bearer second-demo-key"),
                ("POST", "https://api.openai.com/v1/responses", "Bearer second-demo-key"),
            ],
        )

    def test_requires_completed_event(self):
        self.client.list_models()
        partial = {"type": "response.output_text.delta", "delta": '{"text":"仅有片段"}'}
        terminal_events = [
            (None, StreamInterrupted),
            ({"type": "response.incomplete"}, StreamInterrupted),
            ({"type": "response.failed", "response": {"error": {"code": "insufficient_quota"}}}, QuotaExceeded),
            ({"type": "error", "code": "invalid_api_key"}, APIKeyRejected),
            ({"type": "error", "code": "slow_down"}, RateLimited),
        ]
        for terminal_event, error in terminal_events:
            with self.subTest(terminal_event=terminal_event):
                self.events = [partial]
                if terminal_event is not None:
                    self.events.append(terminal_event)
                with self.assertRaises(error):
                    self.translate("gpt-6-luna")

    def test_requires_text_in_the_completed_response(self):
        self.client.list_models()
        self.events = [
            {"type": "response.output_text.delta", "delta": '{"text":"仅有片段","term_explanation":null}'},
            {"type": "response.completed", "response": {"status": "completed"}},
        ]
        with self.assertRaises(StreamInterrupted):
            self.translate("gpt-6-luna")

    def test_distinguishes_a_read_timeout_from_a_disconnected_stream(self):
        for error, message in (
            (httpx.ReadTimeout, "等待 OpenAI 翻译响应超时。"),
            (httpx.ConnectTimeout, "OpenAI 翻译请求超时。"),
            (httpx.RemoteProtocolError, "OpenAI 翻译连接已中断。"),
        ):
            with self.subTest(error=error):
                def interrupted(request, failure=error):
                    if request.url.path == "/v1/responses":
                        raise failure("transport diagnostic", request=request)
                    return self.serve(request)

                with httpx.Client(transport=httpx.MockTransport(interrupted)) as http:
                    client = OpenAIClient(http, api_key="first-demo-key")
                    client.list_models()
                    service = TranslationService(client)
                    with self.assertRaises(StreamInterrupted) as failure:
                        service.translate(TranslationRequest(Direction.LIVE, "LoS", "", "gpt-6-luna"))
                    self.assertEqual(str(failure.exception), message)

    def test_http_errors_distinguish_api_key_quota_rate_and_model(self):
        self.client.list_models()
        for status, error_body, error_type in [
            (401, {"error": {"code": "invalid_api_key"}}, APIKeyRejected),
            (429, {"error": {"code": "insufficient_quota"}}, QuotaExceeded),
            (429, {"error": {"code": "organization_spend_limit_exceeded"}}, QuotaExceeded),
            (429, {"error": {"code": "project_spend_limit_exceeded"}}, QuotaExceeded),
            (429, {"error": {"code": "organization_usage_limit_exceeded"}}, QuotaExceeded),
            (429, {"error": {"code": "rate_limit_exceeded"}}, RateLimited),
            (404, {"error": {"code": "model_not_found"}}, ModelUnavailable),
        ]:
            with self.subTest(status=status, error=error_body):
                self.response_error = (status, error_body)
                with self.assertRaises(error_type) as failure:
                    self.translate("gpt-6-luna")
                self.assertEqual(failure.exception.request_id, "demo-request")
                self.assertNotIn("first-demo-key", str(failure.exception))

    def test_rate_limit_reports_the_delay_requested_by_the_api(self):
        self.client.list_models()
        self.response_error = (429, {"error": {"code": "rate_limit_exceeded"}})
        for headers, delay in [
            ({"retry-after-ms": "1500", "retry-after": "9"}, 1.5),
            ({"retry-after": "2"}, 2.0),
            ({"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"}, None),
            ({"retry-after-ms": "soon"}, None),
            ({}, None),
        ]:
            with self.subTest(headers=headers):
                self.error_headers = headers
                with self.assertRaises(RateLimited) as failure:
                    self.translate("gpt-6-luna")
                self.assertEqual(failure.exception.retry_after, delay)

    def test_rate_limit_inside_the_stream_has_no_requested_delay(self):
        self.client.list_models()
        self.events = [{"type": "error", "code": "rate_limit_exceeded"}]
        with self.assertRaises(RateLimited) as failure:
            self.translate("gpt-6-luna")
        self.assertIsNone(failure.exception.retry_after)

    def test_rejects_model_removed_by_service_before_another_inference(self):
        self.client.list_models()
        self.response_error = (404, {"error": {"code": "model_not_found"}})
        with self.assertRaises(ModelUnavailable):
            self.translate("gpt-6-luna")
        self.assertIsNone(self.client.recommended_model)
        with self.assertRaises(ModelUnavailable):
            self.translate("gpt-6-luna")
        self.assertEqual([method for method, _, _ in self.requests], ["GET", "POST"])

    def test_uses_completed_output_when_it_contains_the_final_text(self):
        self.client.list_models()
        self.events = [
            {"type": "response.output_text.delta", "delta": '{"text":"片段"}'},
            completed('{"text":"最终译文","term_explanation":null}'),
        ]
        self.assertEqual(self.translate("gpt-6-luna").text, "最终译文")

    def translate(self, model_id):
        return self.service.translate(TranslationRequest(Direction.LIVE, "LoS", "", model_id))

    def test_reports_the_usage_of_a_completed_response(self):
        self.client.list_models()
        event = completed('{"text":"卡视野","term_explanation":null}')
        event["response"]["usage"] = {"input_tokens": 321, "output_tokens": 18, "total_tokens": 339}
        self.events = [event]
        self.translate("gpt-6-luna")
        self.assertEqual(self.usages, [Usage(321, 18)])

    def test_completed_response_without_usage_is_reported_as_unknown(self):
        self.client.list_models()
        for usage in (None, {"input_tokens": 3}, {"input_tokens": "3", "output_tokens": 1}, []):
            with self.subTest(usage=usage):
                self.usages.clear()
                event = completed('{"text":"卡视野","term_explanation":null}')
                if usage is not None:
                    event["response"]["usage"] = usage
                self.events = [event]
                self.translate("gpt-6-luna")
                self.assertEqual(self.usages, [None])

    def test_accepted_request_that_breaks_off_is_reported_as_unknown(self):
        self.client.list_models()
        self.events = [{"type": "response.output_text.delta", "delta": "片段"}]
        with self.assertRaises(StreamInterrupted):
            self.translate("gpt-6-luna")
        self.assertEqual(self.usages, [None])

    def test_usage_is_reported_even_when_the_translation_is_invalid(self):
        self.client.list_models()
        event = completed("not JSON")
        event["response"]["usage"] = {"input_tokens": 9, "output_tokens": 4}
        self.events = [event]
        with self.assertRaises(InvalidTranslation):
            self.translate("gpt-6-luna")
        self.assertEqual(self.usages, [Usage(9, 4)])

    def test_refused_requests_and_model_listing_report_no_usage(self):
        self.client.list_models()
        self.response_error = (429, {"error": {"code": "rate_limit_exceeded"}})
        with self.assertRaises(RateLimited):
            self.translate("gpt-6-luna")
        self.assertEqual(self.usages, [])

    def test_request_cancelled_before_sending_reports_no_usage(self):
        self.client.list_models()

        def cancel():
            raise LookupError

        with self.assertRaises(LookupError):
            self.client.respond("gpt-6-luna", instructions="x", input_text="y", output_format={},
                                before_submit=cancel)
        self.assertEqual(self.usages, [])

    def test_client_without_usage_callback_still_translates(self):
        client = OpenAIClient(self.http, api_key="first-demo-key")
        self.events = [completed('{"text":"卡视野","term_explanation":null}')]
        self.assertEqual(TranslationService(client).translate(
            TranslationRequest(Direction.LIVE, "LoS", "", "gpt-6-luna")).text, "卡视野")


def chat_chunks(*chunks, done=True):
    body = "".join(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n" for chunk in chunks)
    return httpx.Response(
        200,
        headers={"Content-Type": "text/event-stream"},
        content=(body + ("data: [DONE]\n\n" if done else "")).encode(),
    )


def chat_delta(content=None, finish_reason=None):
    delta = {} if content is None else {"content": content}
    return {"choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}]}


class CompatibleAddressTests(unittest.TestCase):
    BASE = "https://api.deepseek.com/v1"

    def setUp(self):
        self.requests = []
        self.models_response = httpx.Response(200, json={"object": "list", "data": [
            {"id": "deepseek-chat", "object": "model"}, {"id": "deepseek-reasoner", "object": "model"},
        ]})
        self.chat_error = None
        self.chat_usage = None
        self.http = self.enterContext(httpx.Client(transport=httpx.MockTransport(self.serve)))
        self.usages = []
        self.rejects_usage_option = False
        self.client = OpenAIClient(self.http, api_key="compatible-demo-key", base_url=self.BASE,
                                   on_usage=self.usages.append)
        self.service = TranslationService(self.client)

    def serve(self, request):
        self.requests.append(request)
        if request.url.path == "/v1/models":
            return self.models_response
        if self.chat_error is not None:
            return self.chat_error
        if self.rejects_usage_option and "stream_options" in json.loads(request.content):
            return httpx.Response(400, json={"error": {"message": "Unknown parameter: stream_options"}})
        if self.chat_usage is not None:
            return chat_chunks(
                chat_delta('{"text":"卡视野","term_explanation":null}'), chat_delta(finish_reason="stop"),
                {"choices": [], "usage": self.chat_usage},
            )
        return chat_chunks(
            chat_delta('{"text":"卡视野",'), chat_delta('"term_explanation":null}'), chat_delta(finish_reason="stop"),
        )

    def translate(self, model_id, service=None):
        service = service or self.service
        return service.translate(TranslationRequest(Direction.LIVE, "LoS", "", model_id))

    def test_compatible_address_lists_every_model_by_id(self):
        self.assertEqual(self.client.list_models(), [
            ModelOption("deepseek-chat", "deepseek-chat"), ModelOption("deepseek-reasoner", "deepseek-reasoner"),
        ])
        self.assertEqual(str(self.requests[0].url), "https://api.deepseek.com/v1/models")
        self.assertIsNone(self.client.recommended_model)
        self.assertEqual(self.client.provider, "api.deepseek.com")

    def test_compatible_address_uses_chat_completions(self):
        self.client.list_models()
        self.assertEqual(self.translate("deepseek-chat").text, "卡视野")
        request = self.requests[-1]
        self.assertEqual(request.method, "POST")
        self.assertEqual(str(request.url), "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(request.headers["Authorization"], "Bearer compatible-demo-key")
        payload = json.loads(request.content)
        self.assertEqual(payload["model"], "deepseek-chat")
        self.assertEqual([message["role"] for message in payload["messages"]], ["system", "user"])
        self.assertIn("World of Warcraft", payload["messages"][0]["content"])
        self.assertEqual(json.loads(payload["messages"][1]["content"])["current_message"], "LoS")
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertIs(payload["stream"], True)
        for absent in ("store", "reasoning", "input", "instructions", "text"):
            self.assertNotIn(absent, payload)

    def test_compatible_address_ignores_openai_api_key_env(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-environment-key"}):
            with self.assertRaises(APIKeyRequired):
                OpenAIClient(self.http, base_url=self.BASE)
            self.assertEqual(OpenAIClient(self.http).provider, "OpenAI")

    def test_frozen_program_ignores_openai_api_key_env(self):
        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": "sk-environment-key"}),
            patch.object(sys, "frozen", True, create=True),
            self.assertRaises(APIKeyRequired),
        ):
            OpenAIClient(self.http)

    def test_source_run_reads_openai_api_key_env(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-environment-key"}):
            self.assertEqual(OpenAIClient(self.http)._api_key, "sk-environment-key")

    def test_missing_model_list_allows_typed_model(self):
        for status in (404, 405):
            with self.subTest(status=status):
                self.models_response = httpx.Response(status, json={"error": {"message": "not found"}})
                client = OpenAIClient(self.http, api_key="compatible-demo-key", base_url=self.BASE)
                with self.assertRaises(ModelListUnavailable):
                    client.list_models()
                self.assertEqual(self.translate("typed-model", TranslationService(client)).text, "卡视野")
                self.assertEqual(json.loads(self.requests[-1].content)["model"], "typed-model")
                with self.assertRaises(ModelUnavailable):
                    client.respond("", instructions="x", input_text="y", output_format={})

    def test_invalid_model_list_on_compatible_address_allows_typed_model(self):
        self.models_response = httpx.Response(200, json={"models": ["deepseek-chat"]})
        with self.assertRaises(ModelListUnavailable):
            self.client.list_models()
        self.assertEqual(self.translate("deepseek-chat").text, "卡视野")

    def test_official_address_still_fails_when_model_list_is_missing(self):
        def missing(request):
            return httpx.Response(404, json={"error": {"message": "not found"}})

        with httpx.Client(transport=httpx.MockTransport(missing)) as http:
            client = OpenAIClient(http, api_key="first-demo-key")
            with self.assertRaises(APIError) as failure:
                client.list_models()
            self.assertNotIsInstance(failure.exception, ModelListUnavailable)

    def test_payment_required_is_quota_exceeded(self):
        self.client.list_models()
        self.chat_error = httpx.Response(402, json={"error": {"message": "Insufficient Balance"}})
        with self.assertRaises(QuotaExceeded) as failure:
            self.translate("deepseek-chat")
        self.assertIn("api.deepseek.com", str(failure.exception))
        self.assertNotIn("OpenAI", str(failure.exception))

    def test_rejected_key_names_current_provider(self):
        self.models_response = httpx.Response(401, json={"error": {"message": "Authentication Fails"}})
        with self.assertRaises(APIKeyRejected) as failure:
            self.client.list_models()
        self.assertIn("api.deepseek.com", str(failure.exception))
        self.assertIn("API Key", str(failure.exception))
        self.assertNotIn("OpenAI", str(failure.exception))


    def test_invalid_translation_names_current_provider(self):
        self.client.list_models()
        self.chat_error = chat_chunks(chat_delta("not JSON", finish_reason="stop"))
        with self.assertRaises(InvalidTranslation) as failure:
            self.translate("deepseek-chat")
        self.assertIn("api.deepseek.com", str(failure.exception))
        self.assertNotIn("OpenAI", str(failure.exception))

    def test_asks_for_usage_and_reports_it(self):
        self.client.list_models()
        self.chat_usage = {"prompt_tokens": 280, "completion_tokens": 15, "total_tokens": 295}
        self.translate("deepseek-chat")
        self.assertEqual(json.loads(self.requests[-1].content)["stream_options"], {"include_usage": True})
        self.assertEqual(self.usages, [Usage(280, 15)])

    def test_reply_without_usage_is_reported_as_unknown(self):
        self.client.list_models()
        self.translate("deepseek-chat")
        self.assertEqual(self.usages, [None])

    def test_rejected_usage_option_is_dropped_and_the_request_sent_again(self):
        self.client.list_models()
        self.rejects_usage_option = True
        submissions = []
        text = self.client.respond("deepseek-chat", instructions="x", input_text="y", output_format={},
                                   before_submit=lambda: submissions.append(1))
        self.assertEqual(json.loads(text)["text"], "卡视野")
        self.assertEqual(submissions, [1, 1])
        sent = [json.loads(request.content) for request in self.requests[1:]]
        self.assertEqual(["stream_options" in payload for payload in sent], [True, False])
        self.assertEqual({key: value for key, value in sent[0].items() if key != "stream_options"}, sent[1])
        self.assertEqual(self.usages, [None])
        self.translate("deepseek-chat")
        self.assertEqual(len(self.requests), 4)
        self.assertNotIn("stream_options", json.loads(self.requests[-1].content))
        self.assertEqual(self.usages, [None, None])

    def test_bad_request_for_another_reason_keeps_the_usage_option(self):
        self.client.list_models()
        self.chat_error = httpx.Response(400, json={"error": {"message": "bad request"}})
        with self.assertRaises(APIError):
            self.translate("deepseek-chat")
        self.assertEqual(len(self.requests), 3)
        self.assertEqual(self.usages, [])
        self.chat_error = None
        self.translate("deepseek-chat")
        self.assertIn("stream_options", json.loads(self.requests[-1].content))

    def test_retry_reports_the_error_of_the_second_attempt(self):
        self.client.list_models()
        responses = iter([
            httpx.Response(400, json={"error": {"message": "bad request"}}),
            httpx.Response(402, json={"error": {"message": "Insufficient Balance"}}),
        ])

        def refuse(request):
            return self.models_response if request.url.path == "/v1/models" else next(responses)

        with httpx.Client(transport=httpx.MockTransport(refuse)) as http:
            client = OpenAIClient(http, api_key="compatible-demo-key", base_url=self.BASE)
            with self.assertRaises(QuotaExceeded):
                client.respond("deepseek-chat", instructions="x", input_text="y", output_format={})
