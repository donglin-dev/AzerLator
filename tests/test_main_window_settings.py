import json
from pathlib import Path
from unittest.mock import patch

from panel_case import PanelCase
from test_desktop_service import StillController

from azerlingo.desktop_window import DesktopWindow
from azerlingo.settings import SettingsStore
from azerlingo.usage import Usage

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "assets" / "icon" / "azerlingo.ico"
EXECUTABLE = Path(r"C:\Program Files\AzerLingo\AzerLingo.exe")
LIMIT_STATUS = "今天的用量已达到每日上限，实时翻译已暂停，明天自动恢复。可在主窗口的「token 用量」一栏调高上限。"


class MainWindowSettingsTests(PanelCase):
    def setUp(self):
        super().setUp()
        panel = self.panel
        self.window = DesktopWindow(
            self.root, version="0.0.0", controller=StillController(), presence=panel.presence, run_key=None,
            executable=EXECUTABLE, open_folder=lambda _path: False, quit=lambda: None, icon=ICON,
            ask_directory=lambda **_options: "", run_in_background=lambda work: work(),
            service=panel.service, usage=panel.usage, style=panel.style,
        )

    def save_limit(self, typed):
        section = self.window.usage_section
        section.limit.delete(0, "end")
        section.limit.insert(0, typed)
        section.limit_save.invoke()

    def requests_today(self):
        cells = {}
        for cell in self.window.usage_section.table.grid_slaves():
            place = cell.grid_info()
            cells[int(place["row"]), int(place["column"])] = str(cell.cget("text"))
        return cells[1, 1]

    def test_style_saved_in_the_main_window_is_used_by_the_next_message(self):
        self.start_live()
        section = self.window.style_section
        section.box.insert("1.0", "用口语，短句。")
        section.save_button.invoke()
        self.assertEqual(self.stored_settings().style_prompt, "用口语，短句。")
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.sent == ["Line 1"])
        self.assertIn("用口语，短句。", json.dumps(self.requests[-1], ensure_ascii=False))
        section.reset_button.invoke()
        self.add_messages(("A", "Line 1"), ("B", "Line 2"))
        self.wait_until(lambda: self.sent == ["Line 1", "Line 2"])
        self.assertNotIn("Style preferences", json.dumps(self.requests[-1], ensure_ascii=False))

    def test_limit_saved_in_the_main_window_pauses_and_resumes_live_translation_at_once(self):
        self.start_live()
        self.panel.jobs.usage.record(Usage(900, 100))
        self.save_limit("1000")
        self.assertTrue(self.panel.state.limit_reached)
        self.assertEqual(self.stored_settings().daily_token_limit, 1000)
        self.wait_until(lambda: self.panel._status.get() == LIMIT_STATUS)
        self.assertEqual(self.panel.header.live_switch.cget("text"), "已暂停")
        self.save_limit("")
        self.assertFalse(self.panel.state.limit_reached)
        self.wait_until(lambda: self.panel.header.live_switch.cget("text") == "翻译中")
        self.settle(0.3)
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.sent == ["Line 1"])

    def test_usage_table_in_the_main_window_follows_what_the_panel_translates(self):
        self.window.show()
        self.root.update()
        self.assertEqual(self.requests_today(), "0")
        self.start_live()
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.sent == ["Line 1"])
        self.wait_until(lambda: self.requests_today() == "1")

    def test_failed_save_from_the_main_window_is_also_reported_on_the_panel(self):
        with patch.object(SettingsStore, "save", side_effect=OSError):
            self.save_limit("1000")
        self.assertEqual(self.window.usage_section.status.cget("text"), "没能保存设置。")
        self.panel._update_controls()
        self.assertEqual(self.panel._status.get(), "无法保存本地设置。")
