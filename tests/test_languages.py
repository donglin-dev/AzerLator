import unittest

from azerlingo.languages import (
    TargetLanguage,
    UILanguage,
    chosen_languages,
    defaults_for,
    target_language_from,
    ui_language_from,
)


class LanguagesTests(unittest.TestCase):
    def test_interface_languages(self) -> None:
        self.assertEqual([language.value for language in UILanguage], ["zh-Hans", "zh-Hant", "ja", "en"])
        self.assertEqual(
            [language.native_name for language in UILanguage], ["简体中文", "繁體中文", "日本語", "English"]
        )

    def test_target_languages(self) -> None:
        self.assertEqual(
            [language.value for language in TargetLanguage], ["zh-Hans", "zh-Hant", "ja", "ko", "es", "pt-BR"]
        )
        self.assertEqual(
            [language.native_name for language in TargetLanguage],
            ["简体中文", "繁體中文", "日本語", "한국어", "Español", "Português (Brasil)"],
        )
        self.assertEqual(
            [language.prompt_name for language in TargetLanguage],
            ["Simplified Chinese", "Traditional Chinese", "Japanese", "Korean", "Spanish", "Brazilian Portuguese"],
        )

    def test_both_chinese_scripts_count_as_the_same_language(self) -> None:
        self.assertEqual(TargetLanguage.ZH_HANS.written_forms, "Simplified or Traditional Chinese")
        self.assertEqual(TargetLanguage.ZH_HANT.written_forms, "Simplified or Traditional Chinese")
        self.assertEqual(TargetLanguage.JA.written_forms, "Japanese")
        self.assertEqual(TargetLanguage.KO.written_forms, "Korean")
        self.assertEqual(TargetLanguage.ES.written_forms, "Spanish")
        self.assertEqual(TargetLanguage.PT_BR.written_forms, "Portuguese")

    def test_defaults_follow_the_windows_display_language(self) -> None:
        cases = {
            0x0804: (UILanguage.ZH_HANS, TargetLanguage.ZH_HANS),
            0x1004: (UILanguage.ZH_HANS, TargetLanguage.ZH_HANS),
            0x0404: (UILanguage.ZH_HANT, TargetLanguage.ZH_HANT),
            0x0C04: (UILanguage.ZH_HANT, TargetLanguage.ZH_HANT),
            0x1404: (UILanguage.ZH_HANT, TargetLanguage.ZH_HANT),
            0x0411: (UILanguage.JA, TargetLanguage.JA),
            0x0412: (UILanguage.EN, TargetLanguage.KO),
            0x0C0A: (UILanguage.EN, TargetLanguage.ES),
            0x080A: (UILanguage.EN, TargetLanguage.ES),
            0x0416: (UILanguage.EN, TargetLanguage.PT_BR),
            0x0816: (UILanguage.EN, TargetLanguage.PT_BR),
            0x0409: (UILanguage.EN, TargetLanguage.ZH_HANS),
            0x0407: (UILanguage.EN, TargetLanguage.ZH_HANS),
        }
        for language_id, expected in cases.items():
            with self.subTest(language_id=hex(language_id)):
                self.assertEqual(defaults_for(language_id), expected)

    def test_saved_values_outside_the_supported_set_count_as_unchosen(self) -> None:
        self.assertIs(ui_language_from("ja"), UILanguage.JA)
        self.assertIsNone(ui_language_from("ko"))
        self.assertIsNone(ui_language_from(""))
        self.assertIs(target_language_from("pt-BR"), TargetLanguage.PT_BR)
        self.assertIsNone(target_language_from("en"))
        self.assertIsNone(target_language_from(""))

    def test_new_installation_follows_windows(self) -> None:
        self.assertEqual(
            chosen_languages("", "", upgraded=False, windows_language_id=0x0411),
            (UILanguage.JA, TargetLanguage.JA),
        )

    def test_upgraded_installation_stays_simplified_chinese(self) -> None:
        self.assertEqual(
            chosen_languages("", "", upgraded=True, windows_language_id=0x0411),
            (UILanguage.ZH_HANS, TargetLanguage.ZH_HANS),
        )

    def test_saved_choices_win_over_defaults(self) -> None:
        self.assertEqual(
            chosen_languages("en", "ko", upgraded=True, windows_language_id=0x0411),
            (UILanguage.EN, TargetLanguage.KO),
        )
        self.assertEqual(
            chosen_languages("en", "", upgraded=False, windows_language_id=0x0411),
            (UILanguage.EN, TargetLanguage.JA),
        )


    def test_language_chosen_in_the_installer_sets_both_defaults(self) -> None:
        for chosen, expected in (
            ("zh-Hans", (UILanguage.ZH_HANS, TargetLanguage.ZH_HANS)),
            ("zh-Hant", (UILanguage.ZH_HANT, TargetLanguage.ZH_HANT)),
            ("ja", (UILanguage.JA, TargetLanguage.JA)),
        ):
            for upgraded in (False, True):
                with self.subTest(chosen=chosen, upgraded=upgraded):
                    self.assertEqual(
                        chosen_languages("", "", upgraded=upgraded, windows_language_id=0x0409, installer_language=chosen),
                        expected,
                    )

    def test_english_chosen_in_the_installer_keeps_the_usual_translation_language(self) -> None:
        self.assertEqual(
            chosen_languages("", "", upgraded=False, windows_language_id=0x0412, installer_language="en"),
            (UILanguage.EN, TargetLanguage.KO),
        )
        self.assertEqual(
            chosen_languages("", "", upgraded=False, windows_language_id=0x0804, installer_language="en"),
            (UILanguage.EN, TargetLanguage.ZH_HANS),
        )
        self.assertEqual(
            chosen_languages("", "", upgraded=True, windows_language_id=0x0412, installer_language="en"),
            (UILanguage.EN, TargetLanguage.ZH_HANS),
        )

    def test_saved_choices_win_over_the_installer_language(self) -> None:
        self.assertEqual(
            chosen_languages("zh-Hans", "ko", upgraded=True, windows_language_id=0x0409, installer_language="ja"),
            (UILanguage.ZH_HANS, TargetLanguage.KO),
        )
        self.assertEqual(
            chosen_languages("", "ko", upgraded=True, windows_language_id=0x0409, installer_language="ja"),
            (UILanguage.JA, TargetLanguage.KO),
        )

    def test_unknown_installer_language_is_ignored(self) -> None:
        self.assertEqual(
            chosen_languages("", "", upgraded=False, windows_language_id=0x0411, installer_language="ko"),
            (UILanguage.JA, TargetLanguage.JA),
        )


if __name__ == "__main__":
    unittest.main()
