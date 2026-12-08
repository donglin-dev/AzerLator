import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from azerlator.chat_source import CHANNELS, WHISPER_CHANNELS
from azerlator.languages import TargetLanguage, UILanguage
from azerlator.openai_client import ModelOption
from azerlator.settings import (
    BACKDROP_LEVELS,
    RETENTION_CHOICES,
    Settings,
    SettingsStore,
    settle_languages,
)
from azerlator.window_placement import WindowBounds

LUNA = ModelOption("gpt-6-luna", "GPT-6 Luna")
NANO = ModelOption("gpt-5-nano", "GPT-5 nano")


class SettingsTests(unittest.TestCase):
    def test_persists_available_model(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.save(Settings(LUNA.id, "简短自然", False))
            saved = SettingsStore(Path(directory)).load()
            self.assertEqual(saved, Settings(LUNA.id, "简短自然", False))
            self.assertEqual(saved.available_model([NANO, LUNA]), LUNA.id)
            self.assertEqual(saved.available_model([NANO]), "")

    def test_languages_are_unchosen_until_saved(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            self.assertFalse(store.exists())
            self.assertEqual((store.load().ui_language, store.load().target_language), ("", ""))
            store.path.write_text('{"model_id":"gpt-6-luna"}', encoding="utf-8")
            self.assertTrue(store.exists())
            self.assertEqual((store.load().ui_language, store.load().target_language), ("", ""))

    def test_languages_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.save(Settings(LUNA.id, ui_language="en", target_language="pt-BR"))
            saved = SettingsStore(Path(directory)).load()
            self.assertEqual((saved.ui_language, saved.target_language, saved.model_id), ("en", "pt-BR", LUNA.id))

    def test_language_values_of_the_wrong_type_are_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text('{"model_id":"gpt-6-luna","ui_language":3,"target_language":null}', encoding="utf-8")
            self.assertEqual(store.load(), Settings(model_id=LUNA.id))

    def test_first_start_takes_languages_from_windows_and_saves_them(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            chosen = settle_languages(store, windows_language=lambda: 0x0412)
            self.assertEqual(chosen, (UILanguage.EN, TargetLanguage.KO))
            saved = SettingsStore(Path(directory)).load()
            self.assertEqual((saved.ui_language, saved.target_language), ("en", "ko"))
            self.assertEqual(
                settle_languages(store, windows_language=lambda: 0x0411), (UILanguage.EN, TargetLanguage.KO),
            )

    def test_first_start_after_install_uses_the_language_chosen_in_the_installer(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            chosen = settle_languages(store, windows_language=lambda: 0x0804, installer_language=lambda: "ja")
            self.assertEqual(chosen, (UILanguage.JA, TargetLanguage.JA))
            saved = SettingsStore(Path(directory)).load()
            self.assertEqual((saved.ui_language, saved.target_language), ("ja", "ja"))

    def test_installer_language_does_not_replace_saved_languages(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.save(Settings(LUNA.id, show_original=False, ui_language="zh-Hant", target_language="ko"))
            before = store.path.read_bytes()
            chosen = settle_languages(store, windows_language=lambda: 0x0804, installer_language=lambda: "en")
            self.assertEqual(chosen, (UILanguage.ZH_HANT, TargetLanguage.KO))
            self.assertEqual(store.path.read_bytes(), before)

    def test_upgrade_without_saved_languages_takes_the_installer_language_and_keeps_other_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text('{"model_id":"gpt-6-luna","show_original":false}', encoding="utf-8")
            chosen = settle_languages(store, windows_language=lambda: 0x0804, installer_language=lambda: "zh-Hant")
            self.assertEqual(chosen, (UILanguage.ZH_HANT, TargetLanguage.ZH_HANT))
            self.assertEqual(
                store.load(),
                Settings(LUNA.id, show_original=False, ui_language="zh-Hant", target_language="zh-Hant"),
            )

    def test_upgrade_keeps_simplified_chinese_and_other_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text('{"model_id":"gpt-6-luna","show_original":false}', encoding="utf-8")
            chosen = settle_languages(store, windows_language=lambda: 0x0411)
            self.assertEqual(chosen, (UILanguage.ZH_HANS, TargetLanguage.ZH_HANS))
            self.assertEqual(
                store.load(),
                Settings(LUNA.id, show_original=False, ui_language="zh-Hans", target_language="zh-Hans"),
            )

    def test_damaged_settings_are_not_overwritten_when_settling_languages(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text("{broken", encoding="utf-8")
            chosen = settle_languages(store, windows_language=lambda: 0x0411)
            self.assertEqual(chosen, (UILanguage.ZH_HANS, TargetLanguage.ZH_HANS))
            self.assertEqual(store.path.read_text(encoding="utf-8"), "{broken")

    def test_unwritable_settings_still_give_languages(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            with patch.object(SettingsStore, "save", side_effect=OSError):
                chosen = settle_languages(store, windows_language=lambda: 0x0404)
            self.assertEqual(chosen, (UILanguage.ZH_HANT, TargetLanguage.ZH_HANT))

    def test_unsupported_saved_language_is_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.save(Settings(ui_language="ko", target_language="ja"))
            chosen = settle_languages(store, windows_language=lambda: 0x0409)
            self.assertEqual(chosen, (UILanguage.ZH_HANS, TargetLanguage.JA))
            self.assertEqual(store.load().ui_language, "zh-Hans")

    def test_new_settings_do_not_preselect_a_model(self):
        with tempfile.TemporaryDirectory() as directory:
            saved = SettingsStore(Path(directory)).load()
            self.assertTrue(saved.show_original)
            self.assertEqual(saved.available_model([LUNA]), "")

    def test_old_partial_settings_use_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text('{"model_id":"gpt-6-luna"}', encoding="utf-8")
            self.assertEqual(store.load(), Settings(model_id=LUNA.id))

    def test_base_url_round_trips_and_defaults_to_official(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text('{"model_id":"gpt-6-luna"}', encoding="utf-8")
            self.assertEqual(store.load().api_base_url, "")
            store.save(Settings(api_base_url="https://api.deepseek.com/v1"))
            self.assertEqual(SettingsStore(Path(directory)).load().api_base_url, "https://api.deepseek.com/v1")

    def test_unreadable_settings_fall_back_to_defaults_without_overwriting(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text("{", encoding="utf-8")
            self.assertEqual(store.load(), Settings())
            self.assertEqual(store.path.read_text(encoding="utf-8"), "{")

    def test_window_bounds_round_trip_with_other_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(LUNA.id, "简短自然", False, WindowBounds(-1500, -20, 640, 480))
            SettingsStore(Path(directory)).save(settings)
            self.assertEqual(SettingsStore(Path(directory)).load(), settings)

    def test_new_settings_have_no_saved_window(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(SettingsStore(Path(directory)).load().window)

    def test_bad_window_values_are_ignored_and_keep_other_settings(self):
        bad_windows = (
            '"500x390+10+10"',
            "[10, 10, 500, 390]",
            '{"x": 10, "y": 10, "width": 500}',
            '{"x": "10", "y": 10, "width": 500, "height": 390}',
            '{"x": 10.5, "y": 10, "width": 500, "height": 390}',
            '{"x": true, "y": 10, "width": 500, "height": 390}',
            '{"x": 10, "y": 10, "width": 0, "height": 390}',
            '{"x": 10, "y": 10, "width": 500, "height": -390}',
            "null",
        )
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            for window in bad_windows:
                with self.subTest(window=window):
                    store.path.write_text(f'{{"model_id":"gpt-6-luna","window":{window}}}', encoding="utf-8")
                    self.assertEqual(store.load(), Settings(model_id=LUNA.id))

    def test_checked_load_reports_damaged_files(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            self.assertEqual(store.load_checked(), (Settings(), True))
            for content in ("{", "[1, 2]", '"text"'):
                with self.subTest(content=content):
                    store.path.write_text(content, encoding="utf-8")
                    self.assertEqual(store.load_checked(), (Settings(), False))
            store.save(Settings(LUNA.id))
            self.assertEqual(store.load_checked(), (Settings(LUNA.id), True))


class ChannelSelectionSettingsTests(unittest.TestCase):
    def test_new_and_old_settings_translate_every_supported_channel_type_except_whispers(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            self.assertEqual(set(store.load().live_channels), CHANNELS - WHISPER_CHANNELS)
            store.path.write_text('{"model_id":"gpt-6-luna","show_original":false}', encoding="utf-8")
            loaded = store.load()
            self.assertEqual(set(loaded.live_channels), CHANNELS - WHISPER_CHANNELS)
            self.assertEqual(loaded.live_channel_names, ())

    def test_channel_selection_round_trips_with_other_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(
                LUNA.id, "简短自然", False, WindowBounds(10, 10, 500, 390),
                live_channels=("party",), live_channel_names=(("trade", "交易 - 英语 3"),),
            )
            SettingsStore(Path(directory)).save(settings)
            self.assertEqual(SettingsStore(Path(directory)).load(), settings)

    def test_clearing_every_channel_is_kept_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(LUNA.id, live_channels=(), live_channel_names=())
            SettingsStore(Path(directory)).save(settings)
            loaded = SettingsStore(Path(directory)).load()
            self.assertEqual((loaded.live_channels, loaded.live_channel_names), ((), ()))

    def test_whispers_cannot_be_enabled_from_the_settings_file(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text(
                '{"live_channels":["party","whisper","bnet_whisper"],'
                '"live_channel_names":[["whisper","Moon"]]}', encoding="utf-8",
            )
            loaded = store.load()
            self.assertEqual(loaded.live_channels, ("party",))
            self.assertEqual(loaded.live_channel_names, ())

    def test_bad_channel_values_fall_back_and_keep_other_settings(self):
        bad_types = ('"party"', "[1]", '["party", 2]', '{"party": true}', "null")
        bad_names = ('"trade"', '[["trade"]]', '[["trade", 3]]', '[["party", "小队"]]', '[["trade", ""]]', "null")
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            for types in bad_types:
                with self.subTest(types=types):
                    store.path.write_text(f'{{"model_id":"gpt-6-luna","live_channels":{types}}}', encoding="utf-8")
                    self.assertEqual(store.load(), Settings(model_id=LUNA.id))
            for names in bad_names:
                with self.subTest(names=names):
                    store.path.write_text(
                        f'{{"model_id":"gpt-6-luna","live_channel_names":{names}}}', encoding="utf-8",
                    )
                    self.assertEqual(store.load(), Settings(model_id=LUNA.id))

    def test_unknown_channel_types_are_dropped_without_losing_known_ones(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text('{"live_channels":["party","future_channel","party"]}', encoding="utf-8")
            self.assertEqual(store.load().live_channels, ("party",))

    def test_unhashable_channel_name_entries_are_dropped_without_failing_to_load(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text(
                '{"live_channel_names":[[[], "x"], [{}, "y"], ["trade", ["z"]], ["trade", "Trade - City"]]}',
                encoding="utf-8",
            )
            self.assertEqual(store.load().live_channel_names, (("trade", "Trade - City"),))


class TermExplanationSettingTests(unittest.TestCase):
    def test_old_settings_have_no_choices(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.path.write_text('{"model_id": "gpt-6-luna"}', encoding="utf-8")
            self.assertEqual(store.load().channel_services, ())

    def test_channel_services_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            settings = Settings(model_id="m", channel_services=(("trade", "", "microsoft"), ("channel", "World", "google")))
            store.save(settings)
            self.assertEqual(store.load(), settings)

    def test_unknown_entries_are_ignored_one_by_one(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            entries = [["trade", "", "microsoft"], ["trade2", "", "google"], ["party", "", "bing"], ["guild"], 7,
                       ["channel", "", "google"], ["guild", "", ["openai"]], [["say"], "", "google"]]
            for value, expected in ((entries, (("trade", "", "microsoft"),)), ("trade", ()), ({"trade": 1}, ())):
                with self.subTest(value=value):
                    store.path.write_text(json.dumps({"model_id": "m", "style_prompt": "s", "channel_services": value}),
                                          encoding="utf-8")
                    settings, intact = store.load_checked()
                    self.assertTrue(intact)
                    self.assertEqual((settings.model_id, settings.style_prompt, settings.channel_services),
                                     ("m", "s", expected))

    def test_term_explanation_defaults_on(self):
        contents = ('{"model_id":"gpt-6-luna"}', '{"show_term_explanation":"no"}', '{"show_term_explanation":0}')
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            self.assertTrue(store.load().show_term_explanation)
            for content in contents:
                with self.subTest(content=content):
                    store.path.write_text(content, encoding="utf-8")
                    self.assertTrue(store.load().show_term_explanation)

    def test_yield_setting_defaults_on(self):
        contents = ('{"model_id":"gpt-6-luna"}', '{"yield_to_game_windows":"no"}', '{"yield_to_game_windows":0}')
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            self.assertTrue(store.load().yield_to_game_windows)
            for content in contents:
                with self.subTest(content=content):
                    store.path.write_text(content, encoding="utf-8")
                    self.assertTrue(store.load().yield_to_game_windows)
            store.save(Settings(yield_to_game_windows=False))
            self.assertFalse(SettingsStore(Path(directory)).load().yield_to_game_windows)

    def test_automate_game_chat_defaults_off(self):
        contents = ('{"model_id":"gpt-6-luna"}', '{"automate_game_chat":"yes"}', '{"automate_game_chat":1}',
                    '{"auto_paste_to_game":true}', '{"paste_to_game_chat":true}')
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            self.assertFalse(store.load().automate_game_chat)
            for content in contents:
                with self.subTest(content=content):
                    store.path.write_text(content, encoding="utf-8")
                    self.assertFalse(store.load().automate_game_chat)

    def test_automate_game_chat_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            SettingsStore(Path(directory)).save(Settings(automate_game_chat=True))
            self.assertTrue(SettingsStore(Path(directory)).load().automate_game_chat)
            self.assertFalse(hasattr(Settings(), "auto_paste_to_game"))
            self.assertFalse(hasattr(Settings(), "paste_to_game_chat"))

    def test_term_explanation_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(LUNA.id, "简短自然", False, WindowBounds(10, 20, 640, 480), ("say",))
            store = SettingsStore(Path(directory))
            store.save(replace(settings, show_term_explanation=False))
            saved = SettingsStore(Path(directory)).load()
            self.assertFalse(saved.show_term_explanation)
            self.assertEqual(saved, replace(settings, show_term_explanation=False))
            self.assertEqual(
                (saved.model_id, saved.style_prompt, saved.show_original, saved.window, saved.live_channels),
                (LUNA.id, "简短自然", False, WindowBounds(10, 20, 640, 480), ("say",)),
            )


class BackdropSettingTests(unittest.TestCase):
    def test_backdrop_defaults_to_a_quarter_and_rejects_unknown_levels(self):
        contents = ('{"model_id":"gpt-6-luna"}', '{"backdrop_alpha":"0.4"}', '{"backdrop_alpha":0.33}',
                    '{"backdrop_alpha":-1}', '{"backdrop_alpha":true}')
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            self.assertEqual(store.load().backdrop_alpha, 0.25)
            for content in contents:
                with self.subTest(content=content):
                    store.path.write_text(content, encoding="utf-8")
                    self.assertEqual(store.load().backdrop_alpha, 0.25)

    def test_every_backdrop_level_round_trips(self):
        self.assertEqual(BACKDROP_LEVELS, (0.0, 0.1, 0.2, 0.25, 0.3, 0.4, 0.6, 0.8, 1.0))
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            for level in BACKDROP_LEVELS:
                with self.subTest(level=level):
                    store.save(Settings(LUNA.id, backdrop_alpha=level))
                    self.assertEqual(SettingsStore(Path(directory)).load(), Settings(LUNA.id, backdrop_alpha=level))

    def test_whole_number_levels_written_by_hand_are_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            for content, level in (('{"backdrop_alpha":0}', 0.0), ('{"backdrop_alpha":1}', 1.0)):
                with self.subTest(content=content):
                    store.path.write_text(content, encoding="utf-8")
                    self.assertEqual(store.load().backdrop_alpha, level)


class LiveTextSizeTests(unittest.TestCase):
    def test_text_size_defaults_to_standard_and_rejects_unknown_values(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            self.assertEqual(store.load().live_text_size, "standard")
            for content in ('{"model_id":"gpt-6-luna"}', '{"live_text_size":"huge"}', '{"live_text_size":1}',
                            '{"live_text_size":["large"]}'):
                with self.subTest(content=content):
                    store.path.write_text(content, encoding="utf-8")
                    self.assertEqual(store.load().live_text_size, "standard")

    def test_text_size_round_trips(self):
        with tempfile.TemporaryDirectory() as directory:
            SettingsStore(Path(directory)).save(Settings(live_text_size="large"))
            self.assertEqual(SettingsStore(Path(directory)).load().live_text_size, "large")


class DailyTokenLimitTests(unittest.TestCase):
    def test_no_limit_by_default_and_for_bad_values(self):
        contents = ('{"model_id":"gpt-6-luna"}', '{"daily_token_limit":"5000"}', '{"daily_token_limit":true}',
                    '{"daily_token_limit":-5}', '{"daily_token_limit":1.5}', '{"daily_token_limit":null}')
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            self.assertEqual(store.load().daily_token_limit, 0)
            for content in contents:
                with self.subTest(content=content):
                    store.path.write_text(content, encoding="utf-8")
                    self.assertEqual(store.load().daily_token_limit, 0)

    def test_limit_round_trips_with_other_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            SettingsStore(Path(directory)).save(Settings(model_id="gpt-6-luna", daily_token_limit=200000))
            loaded = SettingsStore(Path(directory)).load()
            self.assertEqual((loaded.model_id, loaded.daily_token_limit), ("gpt-6-luna", 200000))


class HistorySettingTests(unittest.TestCase):
    def test_history_is_off_by_default_without_whispers_and_kept_thirty_days(self):
        self.assertEqual(RETENTION_CHOICES, (7, 30, 90))
        with tempfile.TemporaryDirectory() as directory:
            settings = SettingsStore(Path(directory)).load()
        self.assertFalse(settings.save_history)
        self.assertFalse(settings.history_whispers)
        self.assertEqual(settings.history_days, 30)

    def test_history_settings_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            for days in RETENTION_CHOICES:
                with self.subTest(days=days):
                    saved = Settings(LUNA.id, save_history=True, history_whispers=True, history_days=days)
                    SettingsStore(Path(directory)).save(saved)
                    self.assertEqual(SettingsStore(Path(directory)).load(), saved)

    def test_bad_history_values_fall_back_to_defaults(self):
        contents = ('{"history_days":8}', '{"history_days":"30"}', '{"history_days":true}',
                    '{"history_days":7.0}', '{"history_days":-7}', '{"save_history":1,"history_whispers":"yes"}')
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            for content in contents:
                with self.subTest(content=content):
                    store.path.write_text(content, encoding="utf-8")
                    settings = store.load()
                    self.assertEqual(settings.history_days, 30)
                    self.assertFalse(settings.save_history)
                    self.assertFalse(settings.history_whispers)
