import unittest

from test_desktop_service import GOOGLE, MICROSOFT, OPENAI, DesktopServiceCase

from azerlator import interface_text
from azerlator.block_presence import Presence
from azerlator.channel_services import ROW_CHANNELS
from azerlator.desktop_text import text as words
from azerlator.languages import UILanguage
from azerlator.panel_service import ChannelRow
from azerlator.theme import ALERT

TRADE, WORLD = ("trade", ""), ("channel", "world")


class ChannelsWindowTests(DesktopServiceCase):
    def open(self):
        self.show()
        self.section.channels_button.invoke()
        self.pump(0.1)
        self.channels = self.section.channels
        return self.channels

    def hear(self, name):
        self.service.rows += (ChannelRow(("channel", name), name, None),)

    def values(self, entry=TRADE):
        return list(self.channels.boxes[entry].cget("values"))

    def choose(self, index, entry=TRADE):
        box = self.channels.boxes[entry]
        box.current(index)
        box.event_generate("<<ComboboxSelected>>")
        self.pump(0.05)

    def test_the_button_opens_one_window(self):
        first = self.open()
        self.assertTrue(first.window.winfo_viewable())
        self.assertEqual(first.window.title(), "按频道设置翻译服务")
        self.assertIs(self.open(), first)
        first.window.destroy()
        second = self.open()
        self.assertIsNot(second, first)
        self.assertTrue(second.alive())

    def test_the_window_is_in_front_while_the_game_is_shown(self):
        self.presence = Presence.SHOWN
        self.show()
        self.wait_until(lambda: self.window._top.attributes("-topmost"))
        channels = self.open()
        main = self.window._top
        channels.window.geometry(f"+{main.winfo_rootx() + 20}+{main.winfo_rooty() + 20}")
        self.wait_until(lambda: not main.attributes("-topmost"))
        self.pump(0.1)
        x, y = main.winfo_rootx() + 120, main.winfo_rooty() + 200
        self.assertIs(main.winfo_containing(x, y).winfo_toplevel(), channels.window)

    def test_a_box_offers_the_default_and_three_services(self):
        self.open()
        self.assertEqual(list(self.channels.boxes), [(channel, "") for channel in ROW_CHANNELS])
        self.assertEqual(self.values(), ["默认（OpenAI）", "微软翻译", "谷歌翻译", "OpenAI"])
        self.assertEqual(self.channels.boxes[TRADE].get(), "默认（OpenAI）")
        self.service.change(base_url="https://api.deepseek.com/v1")
        self.channels.refresh()
        self.assertEqual(self.values(), ["默认（api.deepseek.com）", "微软翻译", "谷歌翻译", "api.deepseek.com"])
        self.service.change(provider=MICROSOFT)
        self.pump(0.5)
        self.assertEqual(self.channels.boxes[TRADE].get(), "默认（微软翻译）")

    def test_choosing_saves_at_once(self):
        self.open()
        for index in (1, 1, 2, 3, 0):
            self.choose(index)
        self.assertEqual(self.service.channel_choices,
                         [(TRADE, provider) for provider in (MICROSOFT, MICROSOFT, GOOGLE, OPENAI, None)])
        self.assertEqual(self.channels.boxes[TRADE].get(), "默认（OpenAI）")

    def test_a_choice_that_cannot_be_saved_goes_back(self):
        self.open()
        self.choose(1)
        self.service.accept_service = False
        self.choose(2)
        status = self.channels.status
        self.assertEqual(self.channels.boxes[TRADE].get(), "微软翻译")
        self.assertEqual((status.cget("text"), status.cget("fg")), ("没能保存设置。", ALERT))
        self.assertTrue(status.winfo_ismapped())
        self.service.accept_service = True
        self.choose(2)
        self.assertFalse(status.winfo_ismapped())

    def test_openai_is_missing_without_a_usable_key(self):
        self.open()
        self.choose(3)
        self.assertFalse(self.channels.needs_key.winfo_manager())
        self.service.change(provider=MICROSOFT, openai_usable=False)
        self.channels.refresh()
        self.assertEqual(self.values(), ["默认（微软翻译）", "微软翻译", "谷歌翻译"])
        self.assertEqual(self.channels.boxes[TRADE].get(), "OpenAI")
        self.assertTrue(self.channels.needs_key.winfo_manager())
        self.assertEqual(self.channels.needs_key.cget("text"), "要让频道用 OpenAI，请先在主窗口填写 API Key。")

    def test_a_channel_heard_while_open_is_added(self):
        self.hear("World")
        self.open()
        before = dict(self.channels.boxes)
        self.hear("LookingForGroup")
        self.pump(0.5)
        after = self.channels.boxes
        self.assertEqual(set(after) - set(before), {("channel", "lookingforgroup")})
        self.assertTrue(all(after[entry] is box for entry, box in before.items()))
        self.assertLess(after["channel", "lookingforgroup"].winfo_rooty(), after[WORLD].winfo_rooty())
        self.choose(1, WORLD)
        self.assertEqual(self.service.channel_choices, [(("channel", "World"), MICROSOFT)])

    def test_the_wheel_scrolls_the_window_not_the_choice(self):
        window = self.open().window
        window.geometry(f"{window.winfo_width()}x{window.minsize()[1]}")
        self.pump(0.1)
        self.channels.boxes[TRADE].event_generate("<MouseWheel>", delta=-120)
        self.pump(0.05)
        self.assertGreater(self.channels.viewport.canvasy(0), 0)
        self.assertEqual((self.channels.boxes[TRADE].get(), self.service.channel_choices), ("默认（OpenAI）", []))

    def test_the_keyboard_brings_a_hidden_box_into_view(self):
        window = self.open().window
        window.geometry(f"{window.winfo_width()}x{window.minsize()[1]}")
        self.pump(0.1)
        box = self.channels.boxes["whisper", ""]
        box.focus_force()
        self.pump(0.1)
        viewport = self.channels.viewport
        self.assertLessEqual(box.winfo_rooty() + box.winfo_height(), viewport.winfo_rooty() + viewport.winfo_height())

    def test_texts_fit_in_every_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        self.service.change(openai_usable=False, base_url="https://generativelanguage.googleapis.com/v1beta/openai")
        self.hear("ALongCustomChannelNameTypedBySomeone")
        for language in UILanguage:
            with self.subTest(language=language.value):
                interface_text.use(language)
                self.root = self.make_root()
                self.window = self.make_window(service=self.service)
                self.section = self.window.service_section
                channels = self.open()
                viewport = channels.viewport
                right = viewport.winfo_rootx() + viewport.winfo_width()
                for widget in self.leaves(channels.window):
                    if widget.winfo_ismapped() and widget.winfo_class() in {"Label", "TCombobox"}:
                        self.assertLessEqual(widget.winfo_reqwidth(), widget.winfo_width())
                        self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(), right)
                self.assertTrue(channels.needs_key.winfo_manager())
                self.assertEqual(channels.window.title(), words.CHANNELS_TITLE)

    def leaves(self, widget):
        for child in widget.winfo_children():
            yield child
            yield from self.leaves(child)


if __name__ == "__main__":
    unittest.main()
