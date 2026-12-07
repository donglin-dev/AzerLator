from enum import StrEnum

from azerlator.error_text import text as errors


class TranslationProvider(StrEnum):
    MICROSOFT = "microsoft"
    GOOGLE = "google"
    OPENAI = "openai"


BROWSER_PROVIDERS = frozenset({TranslationProvider.MICROSOFT, TranslationProvider.GOOGLE})


def provider_from(value: str) -> TranslationProvider | None:
    return TranslationProvider(value) if value in TranslationProvider else None


def service_name(provider: TranslationProvider) -> str:
    return {
        TranslationProvider.MICROSOFT: errors.MICROSOFT_NAME,
        TranslationProvider.GOOGLE: errors.GOOGLE_NAME,
    }[provider]


def company_name(provider: TranslationProvider) -> str:
    return {
        TranslationProvider.MICROSOFT: errors.MICROSOFT_COMPANY,
        TranslationProvider.GOOGLE: errors.GOOGLE_COMPANY,
    }[provider]
