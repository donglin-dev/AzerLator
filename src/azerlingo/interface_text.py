from collections.abc import Mapping
from dataclasses import dataclass

from azerlingo.languages import UILanguage

type TextValue = str | tuple[str, ...]


@dataclass(frozen=True)
class Text:
    zh_hans: TextValue
    zh_hant: TextValue
    ja: TextValue
    en: TextValue

    def in_language(self, language: UILanguage) -> TextValue:
        return getattr(self, FIELD_OF_LANGUAGE[language])


FIELD_OF_LANGUAGE = {
    UILanguage.ZH_HANS: "zh_hans",
    UILanguage.ZH_HANT: "zh_hant",
    UILanguage.JA: "ja",
    UILanguage.EN: "en",
}


class CurrentLanguage:
    def __init__(self) -> None:
        self.language = UILanguage.ZH_HANS


_current = CurrentLanguage()


def use(language: UILanguage) -> None:
    _current.language = language


def current() -> UILanguage:
    return _current.language


class Catalog:
    def __init__(self, entries: Mapping[str, Text]) -> None:
        self._entries = dict(entries)

    def __getattr__(self, name: str) -> TextValue:
        try:
            entry = self._entries[name]
        except KeyError:
            raise AttributeError(name) from None
        return entry.in_language(_current.language)

    def names(self) -> tuple[str, ...]:
        return tuple(self._entries)


def catalog(namespace: Mapping[str, object]) -> Catalog:
    return Catalog({name: value for name, value in namespace.items() if isinstance(value, Text)})
