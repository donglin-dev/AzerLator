import ctypes as ct
from enum import StrEnum

PRIMARY_LANGUAGE_MASK = 0x3FF
CHINESE = 0x04
JAPANESE = 0x11
KOREAN = 0x12
SPANISH = 0x0A
PORTUGUESE = 0x16
SIMPLIFIED_CHINESE_IDS = frozenset({0x0804, 0x1004})


class UILanguage(StrEnum):
    ZH_HANS = "zh-Hans"
    ZH_HANT = "zh-Hant"
    JA = "ja"
    EN = "en"

    @property
    def native_name(self) -> str:
        return UI_NATIVE_NAMES[self]


class TargetLanguage(StrEnum):
    ZH_HANS = "zh-Hans"
    ZH_HANT = "zh-Hant"
    JA = "ja"
    KO = "ko"
    ES = "es"
    PT_BR = "pt-BR"

    @property
    def native_name(self) -> str:
        return TARGET_DETAILS[self][0]

    @property
    def prompt_name(self) -> str:
        return TARGET_DETAILS[self][1]

    @property
    def written_forms(self) -> str:
        return TARGET_DETAILS[self][2]


UI_NATIVE_NAMES = {
    UILanguage.ZH_HANS: "简体中文",
    UILanguage.ZH_HANT: "繁體中文",
    UILanguage.JA: "日本語",
    UILanguage.EN: "English",
}
TARGET_DETAILS = {
    TargetLanguage.ZH_HANS: ("简体中文", "Simplified Chinese", "Simplified or Traditional Chinese"),
    TargetLanguage.ZH_HANT: ("繁體中文", "Traditional Chinese", "Simplified or Traditional Chinese"),
    TargetLanguage.JA: ("日本語", "Japanese", "Japanese"),
    TargetLanguage.KO: ("한국어", "Korean", "Korean"),
    TargetLanguage.ES: ("Español", "Spanish", "Spanish"),
    TargetLanguage.PT_BR: ("Português (Brasil)", "Brazilian Portuguese", "Portuguese"),
}
DEFAULTS_BY_PRIMARY_LANGUAGE = {
    JAPANESE: (UILanguage.JA, TargetLanguage.JA),
    KOREAN: (UILanguage.EN, TargetLanguage.KO),
    SPANISH: (UILanguage.EN, TargetLanguage.ES),
    PORTUGUESE: (UILanguage.EN, TargetLanguage.PT_BR),
}


def ui_language_from(value: str) -> UILanguage | None:
    return UILanguage(value) if value in UILanguage else None


def target_language_from(value: str) -> TargetLanguage | None:
    return TargetLanguage(value) if value in TargetLanguage else None


def defaults_for(windows_language_id: int) -> tuple[UILanguage, TargetLanguage]:
    primary = windows_language_id & PRIMARY_LANGUAGE_MASK
    if primary == CHINESE:
        if windows_language_id in SIMPLIFIED_CHINESE_IDS:
            return UILanguage.ZH_HANS, TargetLanguage.ZH_HANS
        return UILanguage.ZH_HANT, TargetLanguage.ZH_HANT
    return DEFAULTS_BY_PRIMARY_LANGUAGE.get(primary, (UILanguage.EN, TargetLanguage.ZH_HANS))


def chosen_languages(
    saved_ui: str, saved_target: str, *, upgraded: bool, windows_language_id: int, installer_language: str = "",
) -> tuple[UILanguage, TargetLanguage]:
    if upgraded:
        default_ui, default_target = UILanguage.ZH_HANS, TargetLanguage.ZH_HANS
    else:
        default_ui, default_target = defaults_for(windows_language_id)
    installed_ui = ui_language_from(installer_language)
    if installed_ui is not None:
        default_ui = installed_ui
        default_target = target_language_from(installed_ui.value) or default_target
    return ui_language_from(saved_ui) or default_ui, target_language_from(saved_target) or default_target


def windows_display_language() -> int:
    return int(ct.WinDLL("kernel32").GetUserDefaultUILanguage())
