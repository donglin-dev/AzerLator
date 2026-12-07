import json
import unittest

import httpx

from azerlator import __version__
from azerlator.api_errors import (
    BROWSER_PAUSES,
    BrowserEndpointChanged,
    BrowserRefused,
    StreamInterrupted,
)
from azerlator.auth import APIError
from azerlator.browser_translation import MAX_DRAFT_LENGTH, BrowserTranslationService
from azerlator.languages import TargetLanguage
from azerlator.live_translation import SubmissionCancelled
from azerlator.translation import (
    MAX_TEXT_LENGTH,
    Direction,
    InvalidTranslation,
    TranslationRequest,
    TranslationResult,
)
from azerlator.translation_provider import (
    BROWSER_PROVIDERS,
    TranslationProvider,
    company_name,
    provider_from,
    service_name,
)

MICROSOFT = TranslationProvider.MICROSOFT
GOOGLE = TranslationProvider.GOOGLE
MICROSOFT_CODES = {
    TargetLanguage.ZH_HANS: "zh-Hans",
    TargetLanguage.ZH_HANT: "zh-Hant",
    TargetLanguage.JA: "ja",
    TargetLanguage.KO: "ko",
    TargetLanguage.ES: "es",
    TargetLanguage.PT_BR: "pt",
}
GOOGLE_CODES = {**MICROSOFT_CODES, TargetLanguage.ZH_HANS: "zh-CN", TargetLanguage.ZH_HANT: "zh-TW"}
SECRET_WORDS = "meet me at the old mill"


def microsoft_reply(text, language="en"):
    return httpx.Response(200, json=[{
        "detectedLanguage": {"language": language, "score": 0.98},
        "translations": [{"text": text, "to": "zh-Hans"}],
    }])


def google_reply(text, language="en"):
    return httpx.Response(200, json=[[[text, "source", None, None, 10]], None, language])


def reply_from(provider, text, language="en"):
    return (microsoft_reply if provider is MICROSOFT else google_reply)(text, language)


def live(text="hello there", **details):
    return TranslationRequest(Direction.LIVE, text, details.pop("style_prompt", ""), "", **details)


def draft(text):
    return TranslationRequest(Direction.REPLY, text, "", "")


def sent_text(provider, request):
    return json.loads(request.content)[0] if provider is MICROSOFT else request.url.params["q"]


def sent_language(provider, request):
    return request.url.params["to" if provider is MICROSOFT else "tl"]


class ProviderTests(unittest.TestCase):
    def test_saved_values_are_read_back(self):
        self.assertEqual([provider.value for provider in TranslationProvider], ["microsoft", "google", "openai"])
        self.assertIs(provider_from("google"), GOOGLE)
        self.assertIsNone(provider_from(""))
        self.assertIsNone(provider_from("bing"))
        self.assertEqual(BROWSER_PROVIDERS, {MICROSOFT, GOOGLE})

    def test_names_exist_only_for_browser_services(self):
        self.assertEqual((service_name(MICROSOFT), company_name(MICROSOFT)), ("微软翻译", "微软"))
        self.assertEqual((service_name(GOOGLE), company_name(GOOGLE)), ("谷歌翻译", "谷歌"))
        for name in (service_name, company_name):
            with self.subTest(name=name.__name__), self.assertRaises(KeyError):
                name(TranslationProvider.OPENAI)


class BrowserTranslationTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.responses = []
        self.http = self.enterContext(httpx.Client(transport=httpx.MockTransport(self.serve)))

    def serve(self, request):
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def translate(self, provider, response, request, **options):
        self.responses.append(response)
        return BrowserTranslationService(self.http, provider).translate(request, **options)

    def failure(self, provider, response, kind, request=None):
        with self.assertRaises(kind) as caught:
            self.translate(provider, response, request or live(SECRET_WORDS))
        self.responses.clear()
        return caught.exception

    def test_microsoft_request_carries_only_the_message(self):
        result = self.translate(MICROSOFT, microsoft_reply("你好"), live(
            previous_messages=("earlier words",), style_prompt="be funny",
        ))

        self.assertEqual(result, TranslationResult("你好", None))
        request, = self.requests
        self.assertEqual(request.method, "POST")
        self.assertEqual(
            str(request.url),
            "https://edge.microsoft.com/translate/translatetext?from=&to=zh-Hans&isEnterpriseClient=false",
        )
        self.assertEqual(json.loads(request.content), ["hello there"])

    def test_google_request_carries_only_the_message(self):
        result = self.translate(GOOGLE, google_reply("你好"), live(
            previous_messages=("earlier words",), style_prompt="be funny",
        ))

        self.assertEqual(result, TranslationResult("你好", None))
        request, = self.requests
        self.assertEqual(request.method, "GET")
        self.assertEqual((request.url.scheme, request.url.host, request.url.path),
                         ("https", "translate.googleapis.com", "/translate_a/single"))
        self.assertEqual(dict(request.url.params),
                         {"client": "gtx", "sl": "auto", "tl": "zh-CN", "dt": "t", "q": "hello there"})
        self.assertEqual(request.content, b"")

    def test_requests_name_azerlator_and_never_send_cookies(self):
        self.http.headers["Authorization"] = "Bearer demo-api-key"
        for provider in (MICROSOFT, GOOGLE):
            with self.subTest(provider=provider.value):
                self.requests.clear()
                first = reply_from(provider, "你好")
                first.headers["Set-Cookie"] = "visitor=1; Path=/"
                self.translate(provider, first, live())
                self.translate(provider, reply_from(provider, "你好"), live())

                self.assertEqual(len(self.requests), 2)
                for request in self.requests:
                    self.assertEqual(request.headers["User-Agent"], f"AzerLator/{__version__}")
                    self.assertNotIn("Cookie", request.headers)
                    self.assertNotIn("Authorization", request.headers)
                    self.assertEqual(request.extensions["timeout"],
                                     {"connect": 5, "read": 5, "write": 5, "pool": 5})

    def test_language_codes(self):
        for provider, codes in ((MICROSOFT, MICROSOFT_CODES), (GOOGLE, GOOGLE_CODES)):
            for target in TargetLanguage:
                with self.subTest(provider=provider.value, target=target.value):
                    self.translate(provider, reply_from(provider, "x"), live(target=target))
                    self.assertEqual(sent_language(provider, self.requests[-1]), codes[target])
            with self.subTest(provider=provider.value, direction="reply"):
                self.translate(provider, reply_from(provider, "x"), draft("你好"))
                self.assertEqual(sent_language(provider, self.requests[-1]), "en")

    def test_live_text_is_expanded_and_drafts_are_not(self):
        for provider in (MICROSOFT, GOOGLE):
            with self.subTest(provider=provider.value):
                self.translate(provider, reply_from(provider, "x"), live("healer oom"))
                self.assertEqual(sent_text(provider, self.requests[-1]), "healer is out of mana")
                self.translate(provider, reply_from(provider, "x"), draft("oom"))
                self.assertEqual(sent_text(provider, self.requests[-1]), "oom")

    def test_characters_that_cannot_be_encoded_are_not_sent(self):
        for provider in (MICROSOFT, GOOGLE):
            for request in (live("hello \ud800there"), draft("hello \ud800there")):
                with self.subTest(provider=provider.value, direction=request.direction.value):
                    self.translate(provider, reply_from(provider, "x"), request)
                    self.assertEqual(sent_text(provider, self.requests[-1]), "hello there")

    def test_google_segments_are_joined(self):
        response = httpx.Response(200, json=[[["你好。", "Hi."], ["再见。", "Bye."]], None, "en"])

        self.assertEqual(self.translate(GOOGLE, response, live("Hi. Bye.")).text, "你好。再见。")

    def test_translations_fit_one_line(self):
        for provider in (MICROSOFT, GOOGLE):
            with self.subTest(provider=provider.value):
                text = self.translate(provider, reply_from(provider, "好\n" * 600), live()).text
                self.assertEqual(len(text), MAX_TEXT_LENGTH)
                self.assertTrue(text.startswith("好 好 "))

    def test_a_message_in_the_target_language_stays_as_written(self):
        cases = (
            (TargetLanguage.ZH_HANS, "zh-Hant"), (TargetLanguage.ZH_HANS, "zh-TW"), (TargetLanguage.PT_BR, "pt"),
        )
        for provider in (MICROSOFT, GOOGLE):
            for target, detected in cases:
                with self.subTest(provider=provider.value, target=target.value, detected=detected):
                    result = self.translate(
                        provider, reply_from(provider, "changed", detected), live("as written", target=target),
                    )
                    self.assertEqual(result, TranslationResult("as written", None))
            with self.subTest(provider=provider.value, direction="reply"):
                result = self.translate(provider, reply_from(provider, "changed", "zh-TW"), draft("as written"))
                self.assertEqual(result.text, "changed")

    def test_an_untranslated_or_empty_result_shows_the_original(self):
        cases = {
            "microsoft empty": (MICROSOFT, microsoft_reply("")),
            "microsoft echo": (MICROSOFT, microsoft_reply("healer is out of mana")),
            "google other case": (GOOGLE, google_reply("Healer is out of mana")),
            "google empty": (GOOGLE, google_reply("")),
            "google null": (GOOGLE, httpx.Response(200, json=[None, None, "en"])),
            "google echo": (GOOGLE, google_reply("healer is out of mana")),
        }
        for name, (provider, response) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(self.translate(provider, response, live("healer oom")),
                                 TranslationResult("healer oom", None))

    def test_a_smiley_that_comes_back_full_width_stays_as_written(self):
        self.assertEqual(self.translate(GOOGLE, google_reply("：D"), live(":D")).text, ":D")

    def test_an_empty_reply_is_an_error(self):
        for provider in (MICROSOFT, GOOGLE):
            with self.subTest(provider=provider.value):
                self.failure(provider, reply_from(provider, " "), InvalidTranslation, draft("你好"))

    def test_refusals_pause(self):
        for provider, name in ((MICROSOFT, "微软翻译"), (GOOGLE, "谷歌翻译")):
            for status in (401, 403, 429, 302):
                with self.subTest(provider=provider.value, status=status):
                    self.requests.clear()
                    error = self.failure(
                        provider,
                        httpx.Response(status, headers={"Location": "https://example.com/sorry"}),
                        BrowserRefused,
                    )
                    self.assertIsInstance(error, BROWSER_PAUSES)
                    self.assertEqual(str(error), f"{name}拒绝了请求，已暂停。过一会儿再试，或换一个翻译服务。")
                    self.assertEqual(error.status_code, status)
                    self.assertEqual(len(self.requests), 1)

    def test_unreadable_replies_mean_the_endpoint_changed(self):
        page = "<html>Sign in to continue</html>"
        shared = {
            "400": lambda: httpx.Response(400, text=page),
            "404": lambda: httpx.Response(404, text=page),
            "410": lambda: httpx.Response(410, text=page),
            "page": lambda: httpx.Response(200, html=page),
            "bad bytes": lambda: httpx.Response(200, content=b"\xff\xfe\xfd"),
            "list": lambda: httpx.Response(200, json=[]),
            "object": lambda: httpx.Response(200, json={}),
            "string": lambda: httpx.Response(200, json="Sign in"),
            "list of strings": lambda: httpx.Response(200, json=["Sign in"]),
        }
        own = {
            MICROSOFT: {
                "number": lambda: microsoft_reply(7),
                "no translation": lambda: httpx.Response(200, json=[{"translations": []}]),
            },
            GOOGLE: {
                "number": lambda: google_reply(7),
                "segment strings": lambda: httpx.Response(200, json=[["Sign in"], None, "en"]),
            },
        }
        for provider, name in ((MICROSOFT, "微软翻译"), (GOOGLE, "谷歌翻译")):
            for case, response in {**shared, **own[provider]}.items():
                with self.subTest(provider=provider.value, case=case):
                    error = self.failure(provider, response(), BrowserEndpointChanged)
                    self.assertIsInstance(error, BROWSER_PAUSES)
                    self.assertEqual(str(error), f"{name}的接口可能变了，已暂停。请换一个翻译服务，或查看有没有新版。")
                    self.assertIsNone(error.__cause__)
                    self.assertTrue(error.__suppress_context__ or error.__context__ is None)

    def test_a_missing_detected_language_still_shows_the_translation(self):
        cases = {
            "microsoft": (MICROSOFT, httpx.Response(200, json=[{"translations": [{"text": "你好"}]}])),
            "google": (GOOGLE, httpx.Response(200, json=[[["你好", "hello"]]])),
        }
        for name, (provider, response) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(self.translate(provider, response, live()).text, "你好")

    def test_server_and_network_failures_skip_one_message(self):
        cases = {
            "503": (lambda: httpx.Response(503), APIError),
            "read timeout": (lambda: httpx.ReadTimeout(SECRET_WORDS), StreamInterrupted),
            "connect timeout": (lambda: httpx.ConnectTimeout(SECRET_WORDS), StreamInterrupted),
            "no connection": (lambda: httpx.ConnectError(SECRET_WORDS), StreamInterrupted),
        }
        for provider, company in ((MICROSOFT, "微软"), (GOOGLE, "谷歌")):
            for case, (response, kind) in cases.items():
                with self.subTest(provider=provider.value, case=case):
                    error = self.failure(provider, response(), kind)
                    self.assertNotIsInstance(error, BROWSER_PAUSES)
                    self.assertIsNone(error.__cause__)
                    self.assertTrue(error.__suppress_context__ or error.__context__ is None)
                    self.assertIn(company, str(error))
                    self.assertNotIn(SECRET_WORDS, str(error))
                    self.assertNotIn("http", str(error))

    def test_a_cancelled_message_is_never_sent(self):
        def cancel():
            raise SubmissionCancelled

        for provider in (MICROSOFT, GOOGLE):
            with self.subTest(provider=provider.value):
                with self.assertRaises(SubmissionCancelled):
                    self.translate(provider, reply_from(provider, "x"), live(), before_submit=cancel)
                self.assertEqual(self.requests, [])

    def test_the_cancellation_check_runs_once_before_sending(self):
        for provider in (MICROSOFT, GOOGLE):
            with self.subTest(provider=provider.value):
                self.requests.clear()
                sent_before_check = []
                self.translate(provider, reply_from(provider, "x"), live(),
                               before_submit=lambda seen=sent_before_check: seen.append(len(self.requests)))
                self.assertEqual(sent_before_check, [0])
                self.assertEqual(len(self.requests), 1)

    def test_an_empty_message_is_not_sent(self):
        for provider in (MICROSOFT, GOOGLE):
            with self.subTest(provider=provider.value), self.assertRaisesRegex(ValueError, "待翻译的消息为空。"):
                self.translate(provider, reply_from(provider, "x"), draft(" \n"))
        self.assertEqual(self.requests, [])

    def test_a_long_draft_is_not_sent(self):
        for provider in (MICROSOFT, GOOGLE):
            with self.subTest(provider=provider.value):
                self.requests.clear()
                with self.assertRaises(ValueError) as caught:
                    self.translate(provider, reply_from(provider, "x"), draft("好" * (MAX_DRAFT_LENGTH + 1)))
                self.assertEqual(str(caught.exception), "草稿太长，最多 1000 个字符。")
                self.assertEqual(self.requests, [])
                self.responses.clear()
                self.translate(provider, reply_from(provider, "x"), draft("好" * MAX_DRAFT_LENGTH))
                self.assertEqual(sent_text(provider, self.requests[-1]), "好" * 1000)


if __name__ == "__main__":
    unittest.main()
