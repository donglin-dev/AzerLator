from test_desktop_usage import DesktopSettingsCase

from azerlator.theme import ALERT, INK
from azerlator.translation_provider import TranslationProvider

LONG_STYLE = "\n".join(f"第 {number} 条要求" for number in range(1, 13))


class StyleSectionTests(DesktopSettingsCase):
    def setUp(self):
        super().setUp()
        self.section = self.window.style_section

    def typed(self):
        return self.section.box.get("1.0", "end-1c")

    def type_style(self, style):
        self.section.box.delete("1.0", "end")
        self.section.box.insert("1.0", style)

    def page(self):
        return self.window._viewport.canvasy(0)

    def wheel(self, delta=-120):
        self.section.box.event_generate("<MouseWheel>", delta=delta)
        self.pump(0.05)

    def test_box_shows_the_saved_style(self):
        self.assertEqual(self.typed(), "")
        self.style.stored = "用口语，短句。"
        shown = self.window_on(self.make_root(), style=self.style)
        self.assertEqual(shown.style_section.box.get("1.0", "end-1c"), "用口语，短句。")

    def test_section_has_only_the_box_and_two_buttons_under_its_heading(self):
        self.assertEqual(self.texts(), ["翻译风格"])
        self.assertEqual((self.section.save_button.cget("text"), self.section.reset_button.cget("text")),
                         ("保存风格", "恢复默认"))

    def test_saving_passes_the_text_and_says_when_it_applies(self):
        self.show()
        self.type_style("用口语，短句。\n")
        self.section.save_button.invoke()
        self.pump(0.05)
        self.assertEqual(self.style.saves, ["用口语，短句。\n"])
        self.assertEqual((self.status(), self.section.status.cget("fg")), ("翻译风格已保存，下条请求生效。", INK))

    def test_style_that_cannot_be_stored_is_reported_and_stays_in_the_box(self):
        self.show()
        self.style.accept = False
        self.type_style("换一种")
        self.section.save_button.invoke()
        self.pump(0.05)
        self.assertEqual((self.status(), self.section.status.cget("fg")), ("没能保存设置。", ALERT))
        self.assertEqual(self.typed(), "换一种")

    def test_reset_puts_the_default_style_in_the_box(self):
        self.show()
        self.style.stored = "用口语，短句。"
        self.type_style("还没保存的字")
        self.section.reset_button.invoke()
        self.pump(0.05)
        self.assertEqual(self.style.resets, 1)
        self.assertEqual(self.typed(), "")
        self.assertEqual((self.status(), self.section.status.cget("fg")), ("下条请求将使用默认翻译风格。", INK))

    def test_reset_that_cannot_be_stored_keeps_the_box(self):
        self.show()
        self.style.accept = False
        self.type_style("还没保存的字")
        self.section.reset_button.invoke()
        self.pump(0.05)
        self.assertEqual(self.typed(), "还没保存的字")
        self.assertEqual((self.status(), self.section.status.cget("fg")), ("没能保存设置。", ALERT))

    def test_unsaved_text_survives_hiding_the_window_and_the_result_line_does_not(self):
        self.show()
        self.type_style("用口语，短句。")
        self.section.save_button.invoke()
        self.type_style("还没保存的字")
        self.window.hide()
        self.show()
        self.assertEqual(self.typed(), "还没保存的字")
        self.assertEqual(self.status(), "")

    def controls(self):
        section = self.section
        return [section.box.cget("state") == "normal", self.enabled(section.save_button),
                self.enabled(section.reset_button)]

    def use(self, *services):
        self.style.used = frozenset(services)
        self.pump(0.3)
        self.assertEqual(self.controls(), [TranslationProvider.OPENAI in services] * 3)

    def test_style_is_greyed_out_for_browser_services(self):
        self.show()
        self.type_style("还没保存的字")
        self.section.save_button.invoke()
        self.use(TranslationProvider.MICROSOFT)
        self.assertEqual(self.texts(), ["翻译风格", "微软和谷歌翻译不支持翻译风格"])
        self.assertEqual(self.status(), "")
        self.use()
        self.assertEqual(self.texts(), ["翻译风格"])
        self.use(TranslationProvider.OPENAI)
        self.assertEqual(self.texts(), ["翻译风格"])
        self.assertEqual(self.typed(), "还没保存的字")

    def test_style_follows_the_services_in_use(self):
        self.show()
        self.use(TranslationProvider.MICROSOFT, TranslationProvider.OPENAI)
        self.assertEqual(self.texts(), ["翻译风格", "微软和谷歌翻译不支持翻译风格"])

    def test_style_is_greyed_out_from_the_start(self):
        self.style.used = frozenset()
        self.style.stored = "短句"
        shown = self.window_on(self.make_root(), style=self.style).style_section
        self.assertEqual((shown.box.cget("state"), shown.box.get("1.0", "end-1c")), ("disabled", "短句"))

    def test_wheel_over_the_box_scrolls_the_page_while_the_keyboard_is_elsewhere(self):
        self.limit_work_area(360)
        self.show()
        self.type_style(LONG_STYLE)
        self.window.service_section.key.focus_force()
        self.pump(0.05)
        self.window._viewport.yview_moveto(0)
        self.pump(0.05)
        self.wheel()
        self.assertGreater(self.page(), 0)
        self.assertEqual(self.section.box.yview()[0], 0)

    def test_wheel_scrolls_the_box_first_while_the_keyboard_is_in_it(self):
        self.limit_work_area(360)
        self.show()
        self.type_style(LONG_STYLE)
        box = self.section.box
        box.focus_force()
        self.pump(0.1)
        box.yview_moveto(0)
        before = self.page()
        self.wheel()
        self.assertGreater(box.yview()[0], 0)
        self.assertEqual(self.page(), before)
        box.yview_moveto(1)
        self.pump(0.05)
        self.wheel()
        self.assertGreater(self.page(), before)
        self.window._viewport.yview_moveto(1)
        self.pump(0.05)
        bottom = self.page()
        first = box.yview()[0]
        self.wheel(120)
        self.assertLess(box.yview()[0], first)
        self.assertEqual(self.page(), bottom)
