import json
from unittest.mock import patch

from panel_case import PanelCase

from azerlator.settings import SettingsStore


class PanelStyleTests(PanelCase):
    def test_style_is_empty_by_default(self):
        self.assertEqual(self.panel.style.style(), "")
        self.assertEqual(self.panel.style.default(), "")

    def test_saved_style_is_stored_without_surrounding_space(self):
        self.assertTrue(self.panel.style.save("  用口语，短句。\n"))
        self.assertEqual(self.panel.style.style(), "用口语，短句。")
        self.assertEqual(self.stored_settings().style_prompt, "用口语，短句。")

    def test_saved_style_is_used_by_the_next_live_message_without_a_restart(self):
        self.start_live()
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.sent == ["Line 1"])
        self.assertNotIn("Style preferences", json.dumps(self.requests[-1], ensure_ascii=False))
        self.assertTrue(self.panel.style.save("用口语，短句。"))
        self.add_messages(("A", "Line 1"), ("B", "Line 2"))
        self.wait_until(lambda: self.sent == ["Line 1", "Line 2"])
        self.assertIn("用口语，短句。", json.dumps(self.requests[-1], ensure_ascii=False))

    def test_reset_goes_back_to_the_default_style(self):
        self.panel.style.save("用口语，短句。")
        self.assertTrue(self.panel.style.reset())
        self.assertEqual(self.panel.style.style(), "")
        self.assertEqual(self.stored_settings().style_prompt, "")

    def test_style_that_cannot_be_stored_keeps_the_previous_one(self):
        self.panel.style.save("用口语，短句。")
        with patch.object(SettingsStore, "save", side_effect=OSError):
            self.assertFalse(self.panel.style.save("换一种"))
            self.assertFalse(self.panel.style.reset())
        self.assertEqual(self.panel.style.style(), "用口语，短句。")
        self.panel._update_controls()
        self.assertEqual(self.panel._status.get(), "无法保存本地设置。")
