import ctypes as ct
import time
import tkinter as tk
import unittest
from ctypes import wintypes as wt
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from roomy_window import give_room
from tk_case import TkCase

from azerlator import desktop_window, interface_text
from azerlator.block_presence import Presence
from azerlator.channel_services import ROW_CHANNELS
from azerlator.desktop_state import BlockSection, BlockView
from azerlator.desktop_text import text as words
from azerlator.desktop_window import DesktopWindow
from azerlator.languages import UILanguage
from azerlator.panel_service import ChannelRow, ServiceView
from azerlator.theme import ALERT
from azerlator.translation_provider import TranslationProvider

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "assets" / "icon" / "azerlator.ico"
EXECUTABLE = Path(r"C:\Program Files\AzerLator\AzerLator.exe")
OFFICIAL = ("GPT-6 Luna  (gpt-6-luna)", "gpt-5-mini")
DEMO_KEY = "demo-key-for-tests"
MINIMUM_FIELD_WIDTH = 100
MICROSOFT, GOOGLE, OPENAI = TranslationProvider
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008

user = ct.WinDLL("user32")
user.GetParent.argtypes = [wt.HWND]
user.GetParent.restype = wt.HWND
user.GetWindowLongPtrW.argtypes = [wt.HWND, ct.c_int]
user.GetWindowLongPtrW.restype = ct.c_ssize_t


class StillController:
    def __init__(self):
        self.section = BlockSection(BlockView.NOT_FOUND, None)
        self.auto_install = False

    def is_fixed_drive(self, _letter):
        return True

    def refresh(self):
        return self.section

    install = recheck = refresh

    def choose(self, _chosen):
        return self.section


class FakeService:
    def __init__(self):
        self.shown = ServiceView(base_url="", key_saved=False, models=(), model="", typed_model=False,
                                 busy=False, ready=False, error="", provider=TranslationProvider.OPENAI, openai_usable=True)
        self.openai_trouble = False
        self.saves = []
        self.save_error = ""
        self.chosen = []
        self.typed = []
        self.accept_model = True
        self.services = []
        self.accept_service = True
        self.rows = tuple(ChannelRow((channel, ""), channel, None) for channel in ROW_CHANNELS)
        self.channel_choices = []

    def change(self, **changes):
        self.shown = replace(self.shown, **changes)

    def view(self):
        return self.shown

    def openai_needs_setup(self):
        return self.openai_trouble

    def save(self, base_url, new_key):
        self.saves.append((base_url, new_key))
        if not self.save_error:
            self.change(busy=True)
        return self.save_error

    def choose_service(self, provider):
        self.services.append(provider)
        if self.accept_service:
            self.change(provider=provider)
        return self.accept_service

    def channel_rows(self):
        return self.rows

    def choose_channel_service(self, entry, provider):
        self.channel_choices.append((entry, provider))
        if self.accept_service:
            self.rows = tuple(replace(row, chosen=provider) if row.entry == entry else row for row in self.rows)
        return self.accept_service

    def choose_model(self, label):
        self.chosen.append(label)
        if self.accept_model:
            self.change(model=label, ready=True)
        return self.accept_model

    def type_model(self, model_id):
        self.typed.append(model_id)
        if self.accept_model:
            self.change(model=model_id.strip(), ready=True)
        return self.accept_model


class DesktopServiceCase(TkCase):
    def setUp(self):
        self.root = self.make_root()
        give_room(self, self.root)
        self.service = FakeService()
        self.presence = Presence.WAITING
        self.window = self.make_window(service=self.service)
        self.section = self.window.service_section

    def make_window(self, **options):
        return DesktopWindow(
            self.root, version="0.0.0", controller=StillController(), presence=lambda: self.presence,
            run_key=None, executable=EXECUTABLE, open_folder=lambda _path: False, quit=lambda: None, icon=ICON,
            ask_directory=lambda **_options: "", run_in_background=lambda work: work(), **options,
        )

    def show(self):
        self.window.show()
        self.pump()

    def pump(self, seconds=0.15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def wait_until(self, condition):
        deadline = time.monotonic() + 3
        while not condition() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertTrue(condition())

    def enabled(self, widget):
        return not widget.instate(["disabled"])

    def texts(self):
        return [widget.cget("text") for widget in descendants(self.section.frame)
                if isinstance(widget, tk.Label) and widget.winfo_manager()]

    def status(self):
        label = self.section.status
        return label.cget("text") if label.winfo_manager() else ""

    def connect(self, **changes):
        options = {"key_saved": True, "models": OFFICIAL, "model": OFFICIAL[0], "ready": True, "busy": False}
        options.update(changes)
        self.service.change(**options)
        self.section.refresh()

    def type_into(self, field, value):
        field.delete(0, "end")
        field.insert(0, value)


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class ServiceChoiceTests(DesktopServiceCase):
    def use(self, provider, **changes):
        self.service.change(provider=provider, **changes)
        self.section.refresh()
        self.pump(0.05)

    def selected(self):
        return [provider for provider, choice in self.section.choices.items() if choice.instate(["selected"])]

    def test_a_new_player_sees_three_choices_and_none_is_selected(self):
        self.use(None)
        self.show()
        self.assertEqual(list(self.section.choices), [MICROSOFT, GOOGLE, OPENAI])
        self.assertEqual([choice.cget("text") for choice in self.section.choices.values()], [
            "微软翻译（免费，不用 Key）", "谷歌翻译（免费，不用 Key）", "OpenAI 或兼容接口（要 API Key，更懂游戏用语）",
        ])
        places = [choice.winfo_rooty() for choice in self.section.choices.values()]
        self.assertEqual(places, sorted(places))
        self.assertEqual(self.selected(), [])
        self.assertFalse(any(choice.instate(["alternate"]) for choice in self.section.choices.values()))
        self.assertFalse(self.section.openai_fields.winfo_ismapped())
        self.assertIn(words.CHOICE_NOTE, self.texts())
        self.assertEqual(self.status(), "")

    def test_one_click_chooses_a_service(self):
        self.use(None)
        self.show()
        self.section.choices[MICROSOFT].invoke()
        self.pump(0.05)
        self.assertEqual(self.service.services, [MICROSOFT])
        self.assertEqual(self.selected(), [MICROSOFT])
        self.assertEqual(self.service.saves, [])

    def test_only_openai_shows_the_key_fields(self):
        self.show()
        self.assertEqual(self.selected(), [OPENAI])
        self.assertTrue(self.section.openai_fields.winfo_ismapped())
        self.assertTrue(self.section.key.winfo_ismapped())
        tall = self.window._frame.winfo_reqheight()
        self.section.choices[GOOGLE].invoke()
        self.pump()
        self.assertFalse(self.section.key.winfo_ismapped())
        self.assertIn(words.CHOICE_NOTE, self.texts())
        self.assertLess(self.window._frame.winfo_reqheight(), tall)
        self.assertEqual(self.window._top.winfo_height(), self.window._frame.winfo_reqheight())
        self.section.choices[OPENAI].invoke()
        self.pump()
        self.assertTrue(self.section.key.winfo_ismapped())
        self.assertEqual(self.window._frame.winfo_reqheight(), tall)

    def test_a_choice_that_cannot_be_saved_goes_back(self):
        self.use(GOOGLE)
        self.show()
        self.service.accept_service = False
        self.section.choices[MICROSOFT].invoke()
        self.pump(0.05)
        self.assertEqual(self.selected(), [GOOGLE])
        self.assertEqual((self.status(), self.section.status.cget("fg")), ("没能保存设置。", ALERT))
        self.service.accept_service = True
        self.section.choices[MICROSOFT].invoke()
        self.pump(0.05)
        self.assertEqual((self.selected(), self.status()), ([MICROSOFT], ""))

    def test_switching_while_a_key_is_being_saved_does_not_claim_it_was_saved(self):
        self.show()
        self.type_into(self.section.key, DEMO_KEY)
        self.section.save_button.invoke()
        self.service.change(busy=False, ready=True)
        self.section.choices[MICROSOFT].invoke()
        self.pump(0.05)
        self.assertEqual(self.status(), "")

    def test_setup_focus_starts_at_the_choices(self):
        for provider, expected in ((None, MICROSOFT), (GOOGLE, GOOGLE)):
            with self.subTest(provider=provider):
                self.use(provider)
                self.window.show_service()
                self.pump(0.05)
                self.assertIs(self.root.focus_get(), self.section.choices[expected])
        self.use(OPENAI)
        self.window.show_service()
        self.pump(0.05)
        self.assertIs(self.root.focus_get(), self.section.key)

    def test_the_openai_choice_is_grey_until_it_is_usable(self):
        self.use(MICROSOFT, openai_usable=False)
        self.show()
        choice = self.section.choices[OPENAI]
        self.assertFalse(self.enabled(choice))
        choice.invoke()
        self.assertEqual(self.service.services, [])
        self.use(MICROSOFT, openai_usable=True)
        self.assertTrue(self.enabled(choice))
        choice.invoke()
        self.assertEqual(self.service.services, [OPENAI])
        self.use(OPENAI, openai_usable=False)
        self.assertTrue(self.enabled(choice))

    def test_the_key_button_opens_and_closes_the_fields(self):
        self.use(MICROSOFT, openai_usable=False)
        self.show()
        button, fields = self.section.key_button, self.section.openai_fields
        self.assertEqual((button.cget("text"), fields.winfo_ismapped()), ("填写 API Key…", 0))
        for shown in (True, False, True):
            button.invoke()
            self.pump(0.05)
            self.assertEqual(bool(fields.winfo_ismapped()), shown)
            self.assertEqual(self.window._top.winfo_height(), self.window._frame.winfo_reqheight())
        self.assertLess(button.winfo_rooty(), self.section.key.winfo_rooty())
        self.use(MICROSOFT, openai_usable=True)
        self.assertEqual((button.cget("text"), fields.winfo_ismapped()), ("修改 API Key 或模型…", 1))
        self.window.hide()
        self.show()
        self.assertFalse(fields.winfo_ismapped())
        self.use(OPENAI)
        self.assertEqual((button.winfo_ismapped(), fields.winfo_ismapped()), (0, 1))

    def test_a_key_saved_beside_microsoft_says_what_comes_next(self):
        self.use(MICROSOFT, ready=True, openai_usable=False)
        self.show()
        self.section.key_button.invoke()
        self.section.save_button.invoke()
        self.assertEqual(self.status(), "正在查询可用模型…")
        self.use(MICROSOFT, busy=False, models=OFFICIAL, key_saved=True)
        self.assertEqual(self.status(), "请选择翻译模型。")
        self.use(MICROSOFT, model=OFFICIAL[0], openai_usable=True)
        self.assertEqual(self.status(), "已保存，现在可以选用 OpenAI 或兼容接口。")

    def test_a_refusal_by_microsoft_does_not_hide_that_the_key_was_saved(self):
        reason = "微软翻译拒绝了请求，已暂停。过一会儿再试，或换一个翻译服务。"
        self.use(MICROSOFT, ready=True, openai_usable=False, error=reason)
        self.show()
        self.assertEqual(self.status(), reason)
        self.section.key_button.invoke()
        self.section.save_button.invoke()
        self.use(MICROSOFT, busy=False, models=OFFICIAL, key_saved=True)
        self.assertEqual(self.status(), "请选择翻译模型。")
        self.use(MICROSOFT, model=OFFICIAL[0], openai_usable=True)
        self.assertEqual(self.status(), "已保存，现在可以选用 OpenAI 或兼容接口。")
        self.use(MICROSOFT, error="另一个问题。")
        self.assertEqual(self.status(), "另一个问题。")

    def test_setup_focus_opens_the_key_fields(self):
        self.use(MICROSOFT, openai_usable=False)
        self.service.openai_trouble = True
        self.window.show_service()
        self.pump(0.05)
        self.assertTrue(self.section.openai_fields.winfo_ismapped())
        self.assertIs(self.root.focus_get(), self.section.key)

    def test_channels_button_needs_a_default(self):
        self.use(None)
        self.show()
        button = self.section.channels_button
        self.assertEqual(button.cget("text"), "按频道设置…")
        self.assertFalse(self.enabled(button))
        self.use(GOOGLE)
        self.assertTrue(self.enabled(button))
        self.assertLess(button.winfo_rootx(), self.section.key_button.winfo_rootx())

    def test_a_paused_browser_service_shows_the_reason(self):
        reason = "微软翻译拒绝了请求，已暂停。过一会儿再试，或换一个翻译服务。"
        self.use(MICROSOFT, ready=True, error=reason)
        self.show()
        self.assertEqual((self.status(), self.section.status.cget("fg")), (reason, ALERT))

    def test_choices_fit_the_window_in_every_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        for language in UILanguage:
            with self.subTest(language=language.value):
                interface_text.use(language)
                self.root = self.make_root()
                window = self.make_window(service=self.service)
                window.show()
                self.root.update()
                for choice in window.service_section.choices.values():
                    self.assertLessEqual(choice.winfo_reqwidth(), window._content_width)
                section = window.service_section
                for usable in (False, True):
                    self.service.change(provider=MICROSOFT, openai_usable=usable)
                    section.refresh()
                    self.root.update()
                    right = window._content.winfo_rootx() + window._content.winfo_width()
                    for button in (section.channels_button, section.key_button):
                        self.assertTrue(button.winfo_ismapped())
                        self.assertLessEqual(button.winfo_reqwidth(), button.winfo_width())
                        self.assertLessEqual(button.winfo_rootx() + button.winfo_width(), right)


class ServiceSectionTests(DesktopServiceCase):
    def test_section_is_absent_without_a_service(self):
        other = self.make_root()
        window = DesktopWindow(
            other, version="0.0.0", controller=StillController(), presence=lambda: Presence.WAITING,
            run_key=None, executable=EXECUTABLE, open_folder=lambda _path: False, quit=lambda: None, icon=ICON,
            ask_directory=lambda **_options: "", run_in_background=lambda work: work(),
        )
        self.assertIsNone(window.service_section)
        window.show_service()
        other.update()
        self.assertTrue(window.visible())

    def test_section_sits_between_the_block_section_and_autostart(self):
        self.show()
        frame = self.section.frame
        self.assertTrue(frame.winfo_ismapped())
        self.assertGreater(frame.winfo_rooty(), self.window._block_section.winfo_rooty())
        self.assertLess(frame.winfo_rooty(), self.window._autostart_part.winfo_rooty())
        self.assertEqual(self.section.heading.cget("text"), "翻译服务")
        self.assertEqual(self.window._top.winfo_height(), self.window._frame.winfo_reqheight())

    def test_rows_are_address_key_and_model_followed_by_the_save_button(self):
        self.show()
        labels = [text for text in self.texts() if text in {"接口地址", "API Key", "翻译模型"}]
        self.assertEqual(labels, ["接口地址", "API Key", "翻译模型"])
        self.assertEqual(self.section.save_button.cget("text"), "保存并刷新模型")
        rows = [self.section.base_url.winfo_rooty(), self.section.key.winfo_rooty(),
                self.section.model.winfo_rooty(), self.section.save_button.winfo_rooty()]
        self.assertEqual(rows, sorted(rows))
        self.assertEqual(len(set(rows)), 4)

    def test_fields_stay_inside_the_window(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        for language in UILanguage:
            with self.subTest(language=language.value):
                interface_text.use(language)
                root = self.make_root()
                window = DesktopWindow(
                    root, version="0.0.0", controller=StillController(), presence=lambda: Presence.WAITING,
                    run_key=None, executable=EXECUTABLE, open_folder=lambda _path: False, quit=lambda: None,
                    icon=ICON, ask_directory=lambda **_options: "", run_in_background=lambda work: work(),
                    service=self.service,
                )
                window.show()
                root.update()
                section = window.service_section
                right = window._content.winfo_rootx() + window._content.winfo_width()
                for field in (section.base_url, section.key, section.model, section.save_button):
                    self.assertLessEqual(field.winfo_rootx() + field.winfo_width(), right)
                    self.assertGreater(field.winfo_width(), window._px(MINIMUM_FIELD_WIDTH))
                self.close_root(root)

    def test_saved_address_is_shown_and_an_empty_one_hints_at_the_official_address(self):
        self.show()
        hint = self.section.base_url_hint
        self.assertEqual(self.section.base_url.get(), "")
        self.assertEqual(hint.cget("text"), "https://api.openai.com/v1")
        self.assertTrue(hint.winfo_manager())
        self.type_into(self.section.base_url, "https://api.deepseek.com")
        self.assertFalse(hint.winfo_manager())
        self.connect(base_url="https://example.com/v1")
        self.assertEqual(self.section.base_url.get(), "https://example.com/v1")

    def test_key_field_hides_what_is_typed_and_tells_whether_a_key_is_saved(self):
        self.show()
        key, hint = self.section.key, self.section.key_hint
        self.assertEqual(key.cget("show"), "•")
        self.assertEqual(hint.cget("text"), "还没有保存")
        self.assertTrue(hint.winfo_manager())
        self.connect()
        self.assertEqual(key.get(), "")
        self.assertEqual(hint.cget("text"), "已保存。要更换时填入新的 API Key")
        self.type_into(key, DEMO_KEY)
        self.assertFalse(hint.winfo_manager())
        self.assertNotIn(DEMO_KEY, self.texts())

    def test_save_passes_both_fields_and_clears_the_key(self):
        self.show()
        self.type_into(self.section.base_url, " https://api.deepseek.com/v1 ")
        self.type_into(self.section.key, DEMO_KEY)
        self.section.save_button.invoke()
        self.assertEqual(self.service.saves, [(" https://api.deepseek.com/v1 ", DEMO_KEY)])
        self.assertEqual(self.section.key.get(), "")
        self.assertEqual(self.section.base_url.get(), " https://api.deepseek.com/v1 ")
        self.assertFalse(self.enabled(self.section.save_button))
        self.assertFalse(self.enabled(self.section.model))
        self.assertEqual(self.status(), "正在查询可用模型…")

    def test_pressing_enter_in_a_field_saves(self):
        self.show()
        self.type_into(self.section.key, DEMO_KEY)
        self.section.key.focus_force()
        self.pump(0.05)
        self.section.key.event_generate("<Return>")
        self.assertEqual(self.service.saves, [("", DEMO_KEY)])

    def test_refused_save_shows_the_reason_and_keeps_the_key(self):
        self.show()
        self.service.save_error = "接口地址须以 https:// 开头"
        self.type_into(self.section.base_url, "http://192.168.1.5/v1")
        self.type_into(self.section.key, DEMO_KEY)
        self.section.save_button.invoke()
        self.assertEqual(self.status(), "接口地址须以 https:// 开头")
        self.assertEqual(str(self.section.status.cget("fg")).upper(), ALERT)
        self.assertEqual(self.section.key.get(), DEMO_KEY)
        self.assertTrue(self.enabled(self.section.save_button))
        self.assertEqual(self.window._top.winfo_height(), self.window._frame.winfo_reqheight())
        self.service.save_error = ""
        self.section.save_button.invoke()
        self.assertEqual(self.status(), "正在查询可用模型…")

    def test_finished_save_shows_the_accepted_address_and_says_it_is_in_use(self):
        self.show()
        self.type_into(self.section.base_url, " https://api.deepseek.com/v1/ ")
        self.type_into(self.section.key, DEMO_KEY)
        self.section.save_button.invoke()
        self.connect(base_url="https://api.deepseek.com/v1")
        self.assertEqual(self.section.base_url.get(), "https://api.deepseek.com/v1")
        self.assertEqual(self.status(), "已保存，小窗现在使用这里的设置。")
        self.assertTrue(self.enabled(self.section.save_button))

    def test_failed_request_shows_its_error_and_keeps_the_typed_address(self):
        self.show()
        self.type_into(self.section.base_url, "https://api.deepseek.com/v1")
        self.type_into(self.section.key, DEMO_KEY)
        self.section.save_button.invoke()
        reason = "请检查 api.deepseek.com 的 API Key 是否对应当前接口地址。"
        self.service.change(busy=False, error=reason, openai_error=reason)
        self.section.refresh()
        self.assertEqual(self.status(), "请检查 api.deepseek.com 的 API Key 是否对应当前接口地址。")
        self.assertEqual(str(self.section.status.cget("fg")).upper(), ALERT)
        self.assertEqual(self.section.base_url.get(), "https://api.deepseek.com/v1")

    def test_typed_text_survives_refreshes_that_change_nothing_about_the_address(self):
        self.show()
        self.type_into(self.section.base_url, "https://api.deep")
        self.type_into(self.section.key, "demo")
        self.section.refresh()
        self.connect()
        self.assertEqual(self.section.base_url.get(), "https://api.deep")
        self.assertEqual(self.section.key.get(), "demo")

    def test_models_are_listed_and_choosing_one_stores_it(self):
        self.show()
        self.assertFalse(self.enabled(self.section.model))
        self.connect(model="", ready=False)
        box = self.section.model
        self.assertEqual(tuple(box.cget("values")), OFFICIAL)
        self.assertEqual(str(box.cget("state")), "readonly")
        self.assertEqual(box.get(), "")
        self.assertEqual(self.status(), "请选择翻译模型。")
        box.set(OFFICIAL[1])
        box.event_generate("<<ComboboxSelected>>")
        self.pump()
        self.assertEqual(self.service.chosen, [OFFICIAL[1]])
        self.assertEqual(self.status(), "已保存，小窗现在使用这里的设置。")

    def test_model_that_cannot_be_stored_goes_back_to_the_saved_one(self):
        self.show()
        self.connect()
        self.service.accept_model = False
        box = self.section.model
        box.set(OFFICIAL[1])
        box.event_generate("<<ComboboxSelected>>")
        self.pump()
        self.assertEqual(box.get(), OFFICIAL[0])

    def test_mouse_wheel_over_the_model_box_does_not_change_the_model(self):
        self.show()
        self.connect()
        box = self.section.model
        box.event_generate("<MouseWheel>", delta=-120)
        self.pump()
        self.assertEqual(box.get(), OFFICIAL[0])
        self.assertEqual(self.service.chosen, [])

    def test_model_name_is_typed_when_the_service_lists_none(self):
        self.show()
        self.connect(models=(), model="", typed_model=True, ready=False)
        box = self.section.model
        self.assertEqual(str(box.cget("state")), "normal")
        self.assertEqual(self.status(), "此接口不提供模型列表，请在「翻译模型」里填写模型名并按回车。")
        box.focus_force()
        self.pump(0.05)
        box.insert(0, " typed-model ")
        box.event_generate("<Return>")
        self.pump()
        self.assertEqual(self.service.typed, [" typed-model "])
        self.assertEqual(box.get(), "typed-model")
        self.assertEqual(self.status(), "已保存，小窗现在使用这里的设置。")
        box.event_generate("<FocusOut>")
        self.pump()
        self.assertEqual(self.service.typed, [" typed-model "])

    def test_trouble_reported_by_the_service_is_shown_as_an_alert(self):
        self.show()
        self.connect(error="请配置有效的 API Key。", ready=False, key_saved=False, models=(), model="")
        self.assertEqual(self.status(), "请配置有效的 API Key。")
        self.assertEqual(str(self.section.status.cget("fg")).upper(), ALERT)
        self.connect(error="")
        self.assertEqual(self.status(), "")
        self.pump()
        self.assertEqual(self.window._top.winfo_height(), self.window._frame.winfo_reqheight())

    def test_section_follows_the_service_while_the_window_is_shown(self):
        self.show()
        self.service.change(key_saved=True, models=OFFICIAL, model=OFFICIAL[0], ready=True)
        self.wait_until(lambda: self.section.model.get() == OFFICIAL[0])
        self.window.hide()
        self.service.change(model=OFFICIAL[1])
        self.pump(0.5)
        self.assertEqual(self.section.model.get(), OFFICIAL[0])

    def test_hiding_the_window_forgets_what_was_typed(self):
        self.show()
        self.connect(base_url="https://example.com/v1")
        self.type_into(self.section.base_url, "https://api.deep")
        self.type_into(self.section.key, DEMO_KEY)
        self.window.hide()
        self.assertEqual(self.section.key.get(), "")
        self.show()
        self.assertEqual(self.section.base_url.get(), "https://example.com/v1")
        self.assertEqual(self.section.key.get(), "")

    def test_show_service_opens_the_window_with_the_keyboard_in_the_key_field(self):
        self.window.show_service()
        self.pump()
        self.assertTrue(self.window.visible())
        self.assertIs(self.window._top.focus_get(), self.section.key)

    def test_show_service_goes_to_the_model_box_once_a_key_is_saved(self):
        self.connect(model="", ready=False)
        self.window.show_service()
        self.pump()
        self.assertIs(self.window._top.focus_get(), self.section.model)


class TallWindowTests(DesktopServiceCase):
    def limit_work_area(self, height):
        real = desktop_window.work_area

        def limited(handle):
            area = real(handle)
            return None if area is None else (area[0], area[1], area[2], area[1] + height)

        self.enterContext(patch.object(desktop_window, "work_area", limited))

    def test_window_never_grows_taller_than_the_work_area_and_scrolls_instead(self):
        self.limit_work_area(400)
        self.show()
        top = self.window._top
        self.assertEqual(top.winfo_height(), 400 - self.window._px(32))
        self.assertTrue(self.window._scrollbar.winfo_ismapped())
        first = self.window._viewport.yview()
        self.assertEqual(first[0], 0)
        self.assertLess(first[1], 1)
        self.section.key.event_generate("<MouseWheel>", delta=-120)
        self.pump()
        self.assertGreater(self.window._viewport.yview()[0], 0)

    def test_keyboard_focus_scrolls_a_hidden_field_into_view(self):
        self.limit_work_area(300)
        self.show()
        viewport = self.window._viewport
        self.window.show_service()
        self.pump()
        key = self.section.key
        self.assertGreaterEqual(key.winfo_rooty(), viewport.winfo_rooty())
        self.assertLessEqual(key.winfo_rooty() + key.winfo_height(), viewport.winfo_rooty() + viewport.winfo_height())

    def test_window_that_fits_has_no_scrollbar(self):
        self.show()
        self.assertFalse(self.window._scrollbar.winfo_ismapped())
        self.assertEqual(self.window._top.winfo_height(), self.window._frame.winfo_reqheight())
        self.section.key.event_generate("<MouseWheel>", delta=-120)
        self.pump()
        self.assertEqual(self.window._viewport.yview()[0], 0)


class AboveOverlayTests(DesktopServiceCase):
    def topmost(self):
        frame = user.GetParent(self.window._top.winfo_id())
        return bool(user.GetWindowLongPtrW(frame, GWL_EXSTYLE) & WS_EX_TOPMOST)

    def take_keyboard(self, widget):
        widget.focus_force()
        self.pump(0.05)

    def test_window_with_the_keyboard_stays_above_the_overlay(self):
        self.presence = Presence.SHOWN
        self.show()
        self.take_keyboard(self.section.key)
        self.wait_until(self.topmost)
        elsewhere = tk.Toplevel(self.root)
        self.take_keyboard(elsewhere)
        self.wait_until(lambda: not self.topmost())

    def test_window_is_not_kept_above_other_windows_while_no_overlay_is_shown(self):
        self.show()
        self.take_keyboard(self.section.key)
        self.pump(0.5)
        self.assertFalse(self.topmost())

    def test_overlay_with_a_note_about_an_old_block_counts_as_shown(self):
        self.presence = Presence.LEGACY
        self.show()
        self.take_keyboard(self.section.key)
        self.wait_until(self.topmost)

    def test_open_model_list_keeps_the_window_above_the_overlay(self):
        self.presence = Presence.SHOWN
        self.show()
        self.connect()
        box = self.section.model
        self.take_keyboard(box)
        self.wait_until(self.topmost)
        box.tk.call("ttk::combobox::Post", box)
        self.addCleanup(lambda: box.tk.call("ttk::combobox::Unpost", box))
        self.pump(0.5)
        self.assertTrue(self.topmost())

    def test_hidden_window_gives_up_its_place_above_the_overlay(self):
        self.presence = Presence.SHOWN
        self.show()
        self.take_keyboard(self.section.key)
        self.wait_until(self.topmost)
        self.window.hide()
        self.assertFalse(self.topmost())


class ServiceTextTests(unittest.TestCase):
    def tearDown(self):
        interface_text.use(UILanguage.ZH_HANS)

    def test_first_use_note_points_to_the_section_below(self):
        self.assertIn("请在下面的「翻译服务」一栏选一个", words.WAITING_NOTE)
        for language in UILanguage:
            interface_text.use(language)
            self.assertIn(words.SERVICE_HEADING, words.WAITING_NOTE)


if __name__ == "__main__":
    unittest.main()
