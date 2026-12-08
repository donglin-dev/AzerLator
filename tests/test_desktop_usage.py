import tkinter as tk
from datetime import date
from unittest.mock import patch

from test_desktop_service import DesktopServiceCase, FakeService, descendants

from azerlator import desktop_window, interface_text
from azerlator.block_presence import Presence
from azerlator.desktop_text import text as words
from azerlator.languages import UILanguage
from azerlator.panel_usage import LimitOutcome
from azerlator.theme import ALERT, INK
from azerlator.translation_provider import TranslationProvider
from azerlator.usage import DayUsage

TODAY = date(2026, 12, 1)


class FakeUsage:
    def __init__(self):
        self.days = ((TODAY, DayUsage()),)
        self.stored = 0
        self.typed = []
        self.outcome = None

    def recent(self):
        return self.days

    def limit(self):
        return self.stored

    def save_limit(self, typed):
        self.typed.append(typed)
        if self.outcome is not None:
            return self.outcome
        self.stored = int(typed.strip() or "0")
        return LimitOutcome.SAVED if self.stored else LimitOutcome.REMOVED


class FakeStyle:
    def __init__(self):
        self.stored = ""
        self.accept = True
        self.saves = []
        self.resets = 0
        self.used = frozenset({TranslationProvider.OPENAI})

    def services(self):
        return self.used

    def style(self):
        return self.stored

    def default(self):
        return ""

    def save(self, style):
        self.saves.append(style)
        if self.accept:
            self.stored = style.strip()
        return self.accept

    def reset(self):
        self.resets += 1
        if self.accept:
            self.stored = ""
        return self.accept


class DesktopSettingsCase(DesktopServiceCase):
    def setUp(self):
        self.root = self.make_root()
        self.service = FakeService()
        self.usage = FakeUsage()
        self.style = FakeStyle()
        self.presence = Presence.WAITING
        self.window = self.make_window(service=self.service, usage=self.usage, style=self.style)
        self.section = self.window.usage_section

    def limit_work_area(self, height):
        real = desktop_window.work_area
        real_primary = desktop_window.primary_work_area

        def limited(handle):
            area = real(handle)
            return None if area is None else (area[0], area[1], area[2], area[1] + height)

        def limited_primary():
            area = real_primary()
            return None if area is None else (area[0], area[1], area[2], area[1] + height)

        self.enterContext(patch.object(desktop_window, "work_area", limited))
        self.enterContext(patch.object(desktop_window, "primary_work_area", limited_primary))

    def window_on(self, root, **options):
        real = self.root
        self.root = root
        try:
            return self.make_window(**options)
        finally:
            self.root = real

    def table(self):
        cells = {}
        for cell in self.section.table.grid_slaves():
            place = cell.grid_info()
            cells[int(place["row"]), int(place["column"])] = str(cell.cget("text"))
        rows = max((row for row, _column in cells), default=-1) + 1
        return [[cells[row, column] for column in range(5)] for row in range(rows)]

    def save_limit(self, typed):
        field = self.section.limit
        field.delete(0, "end")
        field.insert(0, typed)
        self.section.limit_save.invoke()
        self.pump(0.05)


class UsageSectionTests(DesktopSettingsCase):
    def test_section_is_absent_without_a_usage_control(self):
        window = self.window_on(self.make_root())
        self.assertIsNone(window.usage_section)
        self.assertIsNone(window.style_section)

    def test_sections_follow_the_design_order(self):
        self.show()
        window = self.window
        order = window._content.pack_slaves()
        places = [order.index(part) for part in (
            window._block_section, window.service_section.frame, window.style_section.frame,
            window.usage_section.frame, window._autostart_part,
        )]
        self.assertEqual(places, sorted(places))
        self.assertEqual(places[3] - places[1], 2)
        self.assertEqual(window.style_section.heading.cget("text"), "翻译风格")
        self.assertEqual(window.usage_section.heading.cget("text"), "token 用量")

    def test_section_explains_what_is_counted(self):
        notes = "".join(self.texts())
        self.assertIn("只统计本机发出的翻译请求，不显示费用。实际用量和账单以厂商官网为准。", notes)
        self.assertIn("写英文回复不受限制", notes)
        self.assertIn("不返回用量的接口无法计入上限", notes)
        self.assertNotIn("桌面程序", notes)

    def test_usage_note_mentions_browser_services(self):
        self.assertTrue(any(note.endswith("微软和谷歌翻译不计入用量和每日上限。") for note in self.texts()))

    def test_table_lists_today_before_any_request(self):
        self.assertEqual(self.table(), [
            ["日期", "请求", "输入", "输出", "未统计"],
            ["12-01（今天）", "0", "0", "0", "0"],
        ])

    def test_table_follows_new_requests_while_the_window_is_shown(self):
        self.show()
        viewport = self.window._viewport
        height = float(viewport.cget("scrollregion").split()[3])
        self.usage.days = ((TODAY, DayUsage(2, 61200, 7950, 1)), (date(2026, 11, 30), DayUsage(1, 10, 2, 0)))
        self.wait_until(lambda: len(self.table()) == 3)
        self.assertEqual(self.table()[1:], [
            ["12-01（今天）", "2", "61,200", "7,950", "1"],
            ["11-30", "1", "10", "2", "0"],
        ])
        self.wait_until(lambda: float(viewport.cget("scrollregion").split()[3]) > height)
        self.assertEqual(float(viewport.cget("scrollregion").split()[3]), self.window._pad.winfo_reqheight())

    def test_table_is_not_followed_while_the_window_is_hidden(self):
        self.show()
        self.window.hide()
        self.usage.days = ((TODAY, DayUsage(1, 10, 2, 0)),)
        self.pump(0.5)
        self.assertEqual(self.table()[1], ["12-01（今天）", "0", "0", "0", "0"])
        self.show()
        self.assertEqual(self.table()[1], ["12-01（今天）", "1", "10", "2", "0"])

    def test_limit_field_shows_the_saved_limit(self):
        self.assertEqual(self.section.limit.get(), "")
        self.usage.stored = 5000
        shown = self.window_on(self.make_root(), usage=self.usage)
        self.assertEqual(shown.usage_section.limit.get(), "5000")

    def test_saving_passes_what_was_typed_and_shows_the_stored_limit(self):
        self.show()
        self.save_limit(" 200000 ")
        self.assertEqual(self.usage.typed, [" 200000 "])
        self.assertEqual(self.section.limit.get(), "200000")
        self.assertEqual((self.status(), self.section.status.cget("fg")), ("每日上限已保存。", INK))
        self.save_limit("")
        self.assertEqual((self.status(), self.section.status.cget("fg")), ("已取消每日上限。", INK))
        self.assertEqual(self.section.limit.get(), "")

    def test_pressing_enter_in_the_field_saves(self):
        self.show()
        self.section.limit.insert(0, "300")
        self.section.limit.focus_force()
        self.pump(0.05)
        self.section.limit.event_generate("<Return>")
        self.pump(0.05)
        self.assertEqual(self.usage.typed, ["300"])

    def test_refused_limit_is_explained_and_what_was_typed_stays(self):
        self.show()
        self.usage.stored = 5000
        self.usage.outcome = LimitOutcome.INVALID
        self.save_limit("abc")
        self.assertEqual((self.status(), self.section.status.cget("fg")),
                         ("每日上限请填写整数，留空表示不设上限。", ALERT))
        self.assertEqual(self.section.limit.get(), "abc")

    def test_limit_that_cannot_be_stored_is_reported(self):
        self.show()
        self.usage.outcome = LimitOutcome.UNSAVED
        self.save_limit("9000")
        self.assertEqual((self.status(), self.section.status.cget("fg")), ("没能保存设置。", ALERT))

    def test_result_line_goes_away_when_the_window_is_shown_again(self):
        self.show()
        self.save_limit("300")
        self.assertTrue(self.status())
        self.window.hide()
        self.show()
        self.assertEqual(self.status(), "")

    def test_show_usage_opens_the_window_with_the_keyboard_in_the_limit_field(self):
        self.limit_work_area(360)
        self.window.show_usage()
        self.pump()
        self.assertTrue(self.window.visible())
        field = self.section.limit
        self.assertIs(self.window._top.focus_get(), field)
        viewport = self.window._viewport
        self.assertGreaterEqual(field.winfo_rooty(), viewport.winfo_rooty())
        self.assertLessEqual(field.winfo_rooty() + field.winfo_height(),
                             viewport.winfo_rooty() + viewport.winfo_height())

    def test_section_stays_inside_the_window_in_every_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        self.usage.days = ((TODAY, DayUsage(1234, 12345678, 1234567, 123)),)
        for language in UILanguage:
            with self.subTest(language=language.value):
                interface_text.use(language)
                root = self.make_root()
                window = self.window_on(root, usage=self.usage, style=self.style)
                window.show()
                root.update()
                section = window.usage_section
                self.assertEqual(section.heading.cget("text"), words.USAGE_HEADING)
                right = window._content.winfo_rootx() + window._content.winfo_width()
                for widget in descendants(section.frame):
                    if not widget.winfo_ismapped():
                        continue
                    self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(), right, widget)
                    if isinstance(widget, (tk.Label, tk.Entry)) or widget.winfo_class() == "TButton":
                        self.assertGreaterEqual(widget.winfo_width(), min(widget.winfo_reqwidth(), 100), widget)
                for cell in section.table.grid_slaves():
                    self.assertGreaterEqual(cell.winfo_width(), cell.winfo_reqwidth(), cell.cget("text"))
                self.close_root(root)
