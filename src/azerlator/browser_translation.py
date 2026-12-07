from collections.abc import Callable
from unicodedata import normalize

import httpx

from azerlator import __version__
from azerlator.api_errors import (
    BrowserEndpointChanged,
    BrowserRefused,
    StreamInterrupted,
)
from azerlator.auth import APIError
from azerlator.display_text import single_line
from azerlator.error_text import text as errors
from azerlator.game_shorthand import expand
from azerlator.languages import TargetLanguage
from azerlator.translation import (
    MAX_TEXT_LENGTH,
    Direction,
    InvalidTranslation,
    TranslationRequest,
    TranslationResult,
)
from azerlator.translation_provider import (
    TranslationProvider,
    company_name,
    service_name,
)

MICROSOFT_URL = "https://edge.microsoft.com/translate/translatetext"
GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
MAX_DRAFT_LENGTH = 1000
RESPONSE_WAIT = 5
REFUSED_STATUSES = frozenset({401, 403, 429})
ENGLISH = "en"
MICROSOFT_LANGUAGES = {
    TargetLanguage.ZH_HANS: "zh-Hans",
    TargetLanguage.ZH_HANT: "zh-Hant",
    TargetLanguage.JA: "ja",
    TargetLanguage.KO: "ko",
    TargetLanguage.ES: "es",
    TargetLanguage.PT_BR: "pt",
}
GOOGLE_LANGUAGES = {**MICROSOFT_LANGUAGES, TargetLanguage.ZH_HANS: "zh-CN", TargetLanguage.ZH_HANT: "zh-TW"}


class BrowserTranslationService:
    def __init__(self, http: httpx.Client, provider: TranslationProvider):
        self._http = http
        self._provider = provider
        self._build, self._read, self._languages = {
            TranslationProvider.MICROSOFT: (_microsoft_request, _read_microsoft, MICROSOFT_LANGUAGES),
            TranslationProvider.GOOGLE: (_google_request, _read_google, GOOGLE_LANGUAGES),
        }[provider]

    def translate(
        self, request: TranslationRequest, *, before_submit: Callable[[], None] | None = None,
    ) -> TranslationResult:
        live = request.direction is Direction.LIVE
        if not live and len(request.text) > MAX_DRAFT_LENGTH:
            raise ValueError(errors.DRAFT_TOO_LONG.format(MAX_DRAFT_LENGTH))
        sent = single_line(expand(request.text) if live else request.text)
        if not sent:
            raise ValueError(errors.EMPTY_MESSAGE)
        language = self._languages[request.target] if live else ENGLISH
        translated, detected = self._exchange(self._build(sent, language), before_submit)
        text = single_line(translated, MAX_TEXT_LENGTH)
        if live and (not text or _reads_the_same(text, sent) or _same_language(detected, request.target)):
            return TranslationResult(request.text)
        if not text:
            raise InvalidTranslation(errors.TRANSLATION_MISSING.format(company_name(self._provider)))
        return TranslationResult(text)

    def _exchange(self, request: httpx.Request, before_submit: Callable[[], None] | None) -> tuple[str, str]:
        company = company_name(self._provider)
        if before_submit is not None:
            before_submit()
        try:
            response = self._http.send(request, auth=None, follow_redirects=False)
        except httpx.ReadTimeout:
            raise StreamInterrupted(errors.RESPONSE_TIMEOUT.format(company)) from None
        except httpx.TimeoutException:
            raise StreamInterrupted(errors.REQUEST_TIMEOUT.format(company)) from None
        except httpx.RequestError:
            raise StreamInterrupted(errors.CONNECTION_LOST.format(company)) from None
        status = response.status_code
        if status in REFUSED_STATUSES or response.is_redirect:
            raise BrowserRefused(errors.BROWSER_REFUSED.format(service_name(self._provider)), status_code=status)
        if response.is_server_error:
            raise APIError(errors.REQUEST_FAILED.format(company), status_code=status)
        try:
            if not response.is_success:
                raise ValueError
            return self._read(response.json())
        except (IndexError, KeyError, TypeError, ValueError):
            raise BrowserEndpointChanged(
                errors.BROWSER_CHANGED.format(service_name(self._provider)), status_code=status,
            ) from None


def _microsoft_request(text: str, language: str) -> httpx.Request:
    return httpx.Request(
        "POST", MICROSOFT_URL, params={"from": "", "to": language, "isEnterpriseClient": "false"}, json=[text],
        **_options(),
    )


def _google_request(text: str, language: str) -> httpx.Request:
    return httpx.Request(
        "GET", GOOGLE_URL, params={"client": "gtx", "sl": "auto", "tl": language, "dt": "t", "q": text}, **_options(),
    )


def _options() -> dict[str, dict]:
    return {
        "headers": {"User-Agent": f"AzerLator/{__version__}"},
        "extensions": {"timeout": httpx.Timeout(RESPONSE_WAIT).as_dict()},
    }


def _read_microsoft(payload: object) -> tuple[str, str]:
    entry = _typed(_typed(payload, list)[0], dict)
    text = _typed(_typed(entry["translations"], list)[0], dict)["text"]
    detected = entry.get("detectedLanguage")
    return _typed(text, str), _text_or_empty(detected.get("language") if isinstance(detected, dict) else None)


def _read_google(payload: object) -> tuple[str, str]:
    reply = _typed(payload, list)
    segments = [] if reply[0] is None else _typed(reply[0], list)
    text = "".join(_typed(_typed(segment, list)[0], str) for segment in segments)
    return text, _text_or_empty(reply[2] if len(reply) > 2 else None)


def _typed[T](value: object, kind: type[T]) -> T:
    if not isinstance(value, kind):
        raise TypeError
    return value


def _text_or_empty(value: object) -> str:
    return value if isinstance(value, str) else ""


def _reads_the_same(first: str, second: str) -> bool:
    return normalize("NFKC", first).casefold() == normalize("NFKC", second).casefold()


def _same_language(detected: str, target: TargetLanguage) -> bool:
    return detected.partition("-")[0].lower() == target.value.partition("-")[0]
