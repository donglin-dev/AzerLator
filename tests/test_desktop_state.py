import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from azerlator import desktop_state
from azerlator.addon_install import (
    LANGUAGE_FILE,
    AddonState,
    CopyResult,
    InstallRecord,
    InstallRecordStore,
)
from azerlator.block_presence import Presence
from azerlator.desktop_state import (
    BlockController,
    BlockSection,
    BlockView,
    ButtonAction,
    block_texts,
    run_status,
    writing_block_language,
)
from azerlator.desktop_text import RESTART_NOTE
from azerlator.desktop_text import text as words
from azerlator.languages import UILanguage
from azerlator.runtime import ADDON_FILES

NETWORK_PATH = "\\\\host\\share\\WoW"


def any_drive_is_fixed(letter):
    return True


def make_game(parent, name="游戏"):
    game = Path(parent) / name
    forever = game / "_forever_"
    forever.mkdir(parents=True)
    (forever / "Wow.exe").write_bytes(b"exe")
    return game


def install_files(game, source):
    target = game / "_forever_" / "Interface" / "AddOns" / "AzerLator"
    target.mkdir(parents=True, exist_ok=True)
    for name in ADDON_FILES:
        (target / name).write_bytes((source / name).read_bytes())
    return target


class RunStatusTests(unittest.TestCase):
    def test_waiting(self):
        status = run_status(Presence.WAITING, None)
        self.assertFalse(status.alert)
        self.assertFalse(status.filled)
        self.assertFalse(status.square)
        self.assertFalse(status.green)
        self.assertEqual(status.title, "正在等待游戏里的色块")
        self.assertEqual(
            status.note,
            "进入游戏后，小窗会自动出现在游戏画面上。第一次使用时，请在下面的「翻译服务」一栏选一个。",
        )

    def test_shown(self):
        status = run_status(Presence.SHOWN, BlockView.SAME)
        self.assertFalse(status.alert)
        self.assertTrue(status.filled)
        self.assertFalse(status.square)
        self.assertTrue(status.green)
        self.assertEqual(status.title, "已读到游戏里的色块，小窗正在游戏画面上显示")
        self.assertEqual(
            status.note,
            "想暂时关掉整个 AzerLator，请在游戏的插件列表里取消勾选 AzerLator，然后在聊天框输入 /reload。",
        )

    def test_legacy_note_follows_the_block_section(self):
        update = "请点下面的「更新色块」，然后在游戏聊天框输入 /reload。"
        updated = "色块文件已经更新，请在游戏聊天框输入 /reload。"
        expected = {
            BlockView.DIFFERENT: update,
            BlockView.SAME: updated,
            BlockView.INSTALLED_NOW: updated,
            BlockView.INSTALLED_NOW_RUNNING: updated,
            BlockView.MISSING: "请点下面的「安装色块」，然后在游戏聊天框输入 /reload。",
            BlockView.NOT_FOUND: "请先在下面选择游戏目录，再安装色块。",
            BlockView.NOT_WRITABLE: "请按下面的步骤手动复制色块，然后在游戏聊天框输入 /reload。",
            BlockView.LINKED: "请按下面的步骤手动复制色块，然后在游戏聊天框输入 /reload。",
            BlockView.SEARCHING: "请在下面的「游戏里的色块」一栏更新色块，然后在游戏聊天框输入 /reload。",
            None: "请在下面的「游戏里的色块」一栏更新色块，然后在游戏聊天框输入 /reload。",
        }
        self.assertEqual(set(expected) - {None}, set(BlockView))
        for view, note in expected.items():
            with self.subTest(view=view):
                status = run_status(Presence.LEGACY, view)
                self.assertTrue(status.alert)
                self.assertTrue(status.filled)
                self.assertTrue(status.square)
                self.assertFalse(status.green)
                self.assertEqual(status.title, "游戏里的色块是旧版本，现在不能翻译")
                self.assertEqual(status.note, note)

    def test_other_presences_do_not_depend_on_the_block_section(self):
        for view in (None, *BlockView):
            with self.subTest(view=view):
                self.assertEqual(run_status(Presence.NEWER, view), run_status(Presence.NEWER, None))
                self.assertEqual(run_status(Presence.SHOWN, view), run_status(Presence.SHOWN, None))
                self.assertEqual(run_status(Presence.WAITING, view), run_status(Presence.WAITING, None))

    def test_newer(self):
        for view in (None, BlockView.SAME):
            with self.subTest(view=view):
                status = run_status(Presence.NEWER, view)
                self.assertTrue(status.alert)
                self.assertTrue(status.filled)
                self.assertTrue(status.square)
                self.assertEqual(status.title, "游戏里的色块比这个程序新，现在不能翻译")
                self.assertEqual(status.note, "请运行新版的 AzerLator 安装程序。")


class BlockTextsTests(unittest.TestCase):
    game = Path(r"C:\Program Files (x86)\World of Warcraft")

    def texts(self, view, game=game, hint=""):
        return block_texts(BlockSection(view, game, hint))

    def button_pairs(self, texts):
        return [(button.text, button.primary) for button in texts.buttons]

    def test_searching(self):
        texts = self.texts(BlockView.SEARCHING, None)
        self.assertEqual(texts.game_text, "正在寻找游戏目录…")
        self.assertFalse(texts.game_is_path)
        self.assertEqual(texts.directory_button, "")
        self.assertEqual(texts.result, "")
        self.assertEqual(texts.buttons, ())
        self.assertEqual(texts.steps, ())

    def test_installed_now(self):
        texts = self.texts(BlockView.INSTALLED_NOW)
        self.assertEqual(texts.game_text, str(self.game))
        self.assertTrue(texts.game_is_path)
        self.assertEqual(texts.directory_button, "更改…")
        self.assertFalse(texts.directory_primary)
        self.assertEqual(
            texts.result,
            "色块已安装。进入游戏后，色块会出现在游戏画面的角落，小窗随之显示。",
        )
        self.assertFalse(texts.result_alert)
        self.assertEqual(self.button_pairs(texts), [("重新安装", False)])
        self.assertEqual(texts.steps, ())

    def test_installed_now_running(self):
        texts = self.texts(BlockView.INSTALLED_NOW_RUNNING)
        self.assertEqual(
            texts.result,
            "色块已安装。游戏正在运行，请在游戏聊天框输入 /reload，新的色块才会生效。",
        )
        self.assertFalse(texts.result_alert)
        self.assertEqual(self.button_pairs(texts), [("重新安装", False)])

    def test_same(self):
        texts = self.texts(BlockView.SAME)
        self.assertEqual(texts.result, "色块已安装，版本一致。")
        self.assertFalse(texts.result_alert)
        self.assertEqual(self.button_pairs(texts), [("重新安装", False)])
        self.assertEqual(texts.directory_button, "更改…")

    def test_different(self):
        texts = self.texts(BlockView.DIFFERENT)
        self.assertEqual(texts.result, "游戏目录里的色块不是当前版本，需要更新。")
        self.assertTrue(texts.result_alert)
        self.assertEqual(self.button_pairs(texts), [("更新色块", True)])
        self.assertEqual(texts.directory_button, "更改…")

    def test_missing(self):
        texts = self.texts(BlockView.MISSING)
        self.assertEqual(texts.result, "这个游戏目录里还没有安装色块。")
        self.assertTrue(texts.result_alert)
        self.assertEqual(self.button_pairs(texts), [("安装色块", True)])

    def test_not_found(self):
        texts = self.texts(BlockView.NOT_FOUND, None)
        self.assertEqual(texts.game_text, "没有找到")
        self.assertFalse(texts.game_is_path)
        self.assertEqual(texts.directory_button, "选择游戏目录…")
        self.assertTrue(texts.directory_primary)
        self.assertEqual(
            texts.result,
            "没有找到魔兽世界的安装位置。请点「选择游戏目录」，选中魔兽世界的安装文件夹，它通常叫 World of Warcraft。",
        )
        self.assertTrue(texts.result_alert)
        self.assertEqual(texts.buttons, ())

    def test_not_writable(self):
        texts = self.texts(BlockView.NOT_WRITABLE)
        self.assertEqual(texts.result, "没有权限写入游戏目录，请按下面的步骤手动复制：")
        self.assertTrue(texts.result_alert)
        self.assertEqual(
            self.button_pairs(texts),
            [("打开色块文件夹", False), ("打开游戏的 AddOns 文件夹", False), ("重新检查", True)],
        )
        self.assertEqual(
            texts.steps,
            (
                "1. 点下面的两个按钮，打开两个文件夹。",
                "2. 把第一个文件夹里的 AzerLator 文件夹拖进 AddOns 文件夹。",
                "3. Windows 询问权限时，点「继续」。",
                "4. 回到这里，点「重新检查」。",
            ),
        )
        self.assertEqual(texts.directory_button, "更改…")

    def test_linked(self):
        texts = self.texts(BlockView.LINKED)
        self.assertEqual(
            texts.result,
            "游戏目录里的 AzerLator 文件夹是一个链接，不能自动写入。请按下面的步骤手动复制：",
        )
        self.assertTrue(texts.result_alert)
        self.assertEqual(texts.buttons, self.texts(BlockView.NOT_WRITABLE).buttons)
        self.assertEqual(texts.steps, self.texts(BlockView.NOT_WRITABLE).steps)

    def test_hint_texts(self):
        self.assertEqual(
            words.NOT_GAME_HINT,
            "刚才选的文件夹里没有魔兽世界无限服的程序（_forever_\\Wow.exe），请重新选择。",
        )
        self.assertEqual(
            words.NETWORK_HINT,
            "不支持网络位置上的游戏目录，请选择本机硬盘上的文件夹。",
        )

    def test_hint_is_added_above_current_state(self):
        plain = self.texts(BlockView.DIFFERENT)
        hinted = self.texts(BlockView.DIFFERENT, hint=words.NETWORK_HINT)
        self.assertEqual(plain.hint, "")
        self.assertEqual(hinted.hint, words.NETWORK_HINT)
        self.assertTrue(hinted.hint_alert)
        self.assertEqual(hinted.result, plain.result)
        self.assertEqual(hinted.buttons, plain.buttons)
        self.assertEqual(hinted.game_text, plain.game_text)
        self.assertEqual(hinted.directory_button, plain.directory_button)

    def test_hint_replaces_result_when_not_found(self):
        texts = self.texts(BlockView.NOT_FOUND, None, words.NOT_GAME_HINT)
        self.assertEqual(texts.hint, words.NOT_GAME_HINT)
        self.assertEqual(texts.result, "")
        self.assertEqual(texts.game_text, "没有找到")
        self.assertEqual(texts.directory_button, "选择游戏目录…")

    def test_button_actions(self):
        install = [(button.text, button.action) for view in
                   (BlockView.INSTALLED_NOW, BlockView.INSTALLED_NOW_RUNNING, BlockView.SAME,
                    BlockView.DIFFERENT, BlockView.MISSING)
                   for button in self.texts(view).buttons]
        self.assertEqual(install, [
            ("重新安装", ButtonAction.INSTALL), ("重新安装", ButtonAction.INSTALL), ("重新安装", ButtonAction.INSTALL),
            ("更新色块", ButtonAction.INSTALL), ("安装色块", ButtonAction.INSTALL),
        ])
        for view in (BlockView.NOT_WRITABLE, BlockView.LINKED):
            with self.subTest(view=view):
                self.assertEqual(
                    [button.action for button in self.texts(view).buttons],
                    [ButtonAction.OPEN_BUNDLED, ButtonAction.OPEN_ADDONS, ButtonAction.RECHECK],
                )

    def test_at_most_one_primary_button(self):
        for view in BlockView:
            with self.subTest(view=view):
                texts = self.texts(view, None if view in (BlockView.SEARCHING, BlockView.NOT_FOUND) else self.game)
                primaries = [button for button in texts.buttons if button.primary]
                self.assertLessEqual(len(primaries) + int(texts.directory_primary), 1)


class FixedTextTests(unittest.TestCase):
    def test_fixed_texts(self):
        self.assertEqual(words.TITLE, "AzerLator")
        self.assertEqual(words.SUBTITLE, "魔兽世界聊天实时翻译")
        self.assertEqual(words.BLOCK_HEADING, "游戏里的色块")
        self.assertEqual(
            words.BLOCK_INTRO,
            "色块是游戏画面角落的一小条彩色方格，小窗靠它读取聊天。装好后进入游戏，色块会自动出现。"
            "没有出现时，请在角色选择界面点「插件」，勾选 AzerLator。",
        )
        self.assertEqual(words.AUTOSTART_LABEL, "开机时自动启动 AzerLator")
        self.assertEqual(
            words.AUTOSTART_NOTE,
            "开启后，开机时只显示托盘图标，不打开这个窗口。",
        )
        self.assertEqual(
            words.AUTOSTART_SOURCE_NOTE,
            "从源码运行时不能开启，只有安装版可以。",
        )
        self.assertEqual(words.AUTOSTART_FAILED_NOTE, "没能修改开机启动项。")
        self.assertEqual(words.OPEN_LOGS, "打开日志文件夹")
        self.assertEqual(words.QUIT, "退出 AzerLator")
        self.assertEqual(
            words.QUIT_NOTE,
            "退出后小窗不再出现，游戏里的色块仍会显示。要关掉色块，请在游戏的插件列表里取消勾选 AzerLator，"
            "然后在聊天框输入 /reload。",
        )
        self.assertEqual(words.CHOOSE_DIALOG_TITLE, "选择魔兽世界的安装文件夹")
        self.assertEqual(words.GAME_DIRECTORY_LABEL, "游戏目录")

    def test_button_texts(self):
        self.assertEqual(words.REINSTALL, "重新安装")
        self.assertEqual(words.UPDATE_BLOCK, "更新色块")
        self.assertEqual(words.INSTALL_BLOCK, "安装色块")
        self.assertEqual(words.OPEN_BLOCK_FOLDER, "打开色块文件夹")
        self.assertEqual(words.OPEN_ADDONS_FOLDER, "打开游戏的 AddOns 文件夹")
        self.assertEqual(words.RECHECK, "重新检查")
        self.assertEqual(words.CHANGE_DIRECTORY, "更改…")
        self.assertEqual(words.CHOOSE_DIRECTORY, "选择游戏目录…")

    def test_no_forbidden_words_in_any_text(self):
        texts = []
        for name in words.names():
            value = getattr(words, name)
            texts.extend(value if isinstance(value, tuple) else [value])
        for presence in Presence:
            for view in (None, *BlockView):
                status = run_status(presence, view)
                texts.extend([status.title, status.note])
        game = Path(r"C:\WoW")
        for view in BlockView:
            for hint in ("", words.NETWORK_HINT, words.NOT_GAME_HINT):
                block = block_texts(BlockSection(view, game, hint))
                texts.extend(
                    [block.game_text, block.directory_button, block.hint, block.result, *block.steps]
                )
                texts.extend(button.text for button in block.buttons)
        self.assertIn(words.GAME_DIRECTORY_LABEL, texts)
        self.assertGreater(len(texts), 40)
        allowed = ("插件列表", "点「插件」")
        for text in texts:
            with self.subTest(text=text):
                self.assertNotIn("桌面程序", text)
                remainder = text
                for phrase in allowed:
                    remainder = remainder.replace(phrase, "")
                self.assertNotIn("插件", remainder)


class ControllerTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "源"
        self.source.mkdir()
        for name in ADDON_FILES:
            (self.source / name).write_bytes(name.encode())
        self.game = make_game(self.root)
        self.records = InstallRecordStore(self.root / "数据")
        self.found = self.game
        self.running = False
        self.language = UILanguage.JA

    def make(self, **overrides):
        options = {
            "find": lambda: self.found,
            "records": self.records,
            "source": self.source,
            "game_running": lambda: self.running,
            "language": lambda: self.language,
            "is_fixed_drive": any_drive_is_fixed,
        }
        options.update(overrides)
        return BlockController(**options)


class RefreshTests(ControllerTestCase):
    def test_missing(self):
        section = self.make().refresh()
        self.assertEqual(section, BlockSection(BlockView.MISSING, self.game, ""))

    def test_different(self):
        target = install_files(self.game, self.source)
        (target / "AzerLator.lua").write_bytes(b"old")
        self.assertEqual(self.make().refresh().view, BlockView.DIFFERENT)

    def test_same(self):
        install_files(self.game, self.source)
        self.assertEqual(self.make().refresh().view, BlockView.SAME)

    def test_linked(self):
        with patch.object(desktop_state.addon_install, "compare", return_value=AddonState.LINKED):
            self.assertEqual(self.make().refresh().view, BlockView.LINKED)

    def test_not_found(self):
        self.found = None
        section = self.make().refresh()
        self.assertEqual(section, BlockSection(BlockView.NOT_FOUND, None, ""))

    def test_uses_current_from_records_before_searching(self):
        other = make_game(self.root, "别处")
        self.records.save(InstallRecord(current=other))
        searched = []
        controller = self.make(find=lambda: searched.append(1))
        section = controller.refresh()
        self.assertEqual(section.game, other)
        self.assertEqual(searched, [])

    def test_current_that_fails_validation_triggers_search(self):
        self.records.save(InstallRecord(current=self.root / "不存在"))
        self.assertEqual(self.make().refresh().game, self.game)

    def test_network_current_is_not_accessed(self):
        self.records.save(InstallRecord(current=Path(NETWORK_PATH)))
        calls = []
        real_lstat = os.lstat
        real_stat = os.stat

        def recording_lstat(path, *args, **kwargs):
            calls.append(str(path))
            return real_lstat(path, *args, **kwargs)

        def recording_stat(path, *args, **kwargs):
            calls.append(str(path))
            return real_stat(path, *args, **kwargs)

        controller = self.make()
        with patch("os.lstat", recording_lstat), patch("os.stat", recording_stat):
            section = controller.refresh()
        self.assertEqual(section.game, self.game)
        self.assertFalse([call for call in calls if call.startswith("\\\\host")])

    def test_network_current_without_found_game_is_not_found(self):
        self.records.save(InstallRecord(current=Path(NETWORK_PATH)))
        self.found = None
        self.assertEqual(self.make().refresh().view, BlockView.NOT_FOUND)

    def test_refresh_clears_hint(self):
        controller = self.make()
        controller.refresh()
        controller.choose(self.root / "没有游戏")
        self.assertNotEqual(controller.section.hint, "")
        self.assertEqual(controller.refresh().hint, "")

    def test_auto_install_after_refresh_installs_once(self):
        controller = self.make()
        controller.auto_install = True
        section = controller.refresh()
        self.assertEqual(section.view, BlockView.INSTALLED_NOW)
        self.assertFalse(controller.auto_install)
        self.assertEqual(controller.refresh().view, BlockView.SAME)

    def test_auto_install_replaces_another_build_of_the_same_version(self):
        (self.source / "AzerLator.toc").write_bytes(b"## Version: 0.7.0\n")
        install_files(self.game, self.source)
        target = self.game / "_forever_" / "Interface" / "AddOns" / "AzerLator"
        (target / "AzerLator.lua").write_bytes(b"an earlier build")
        controller = self.make()
        self.assertEqual(controller.refresh().view, BlockView.DIFFERENT)
        controller.auto_install = True
        self.assertEqual(controller.refresh().view, BlockView.INSTALLED_NOW)
        for name in ADDON_FILES:
            self.assertEqual((target / name).read_bytes(), (self.source / name).read_bytes())

    def test_auto_install_waits_when_not_found(self):
        self.found = None
        controller = self.make()
        controller.auto_install = True
        self.assertEqual(controller.refresh().view, BlockView.NOT_FOUND)
        self.assertTrue(controller.auto_install)


class InstallTests(ControllerTestCase):
    def test_installed_now(self):
        controller = self.make()
        controller.refresh()
        section = controller.install()
        self.assertEqual(section, BlockSection(BlockView.INSTALLED_NOW, self.game, ""))
        target = self.game / "_forever_" / "Interface" / "AddOns" / "AzerLator"
        for name in ADDON_FILES:
            self.assertEqual((target / name).read_bytes(), name.encode())

    def test_installed_now_running(self):
        self.running = True
        controller = self.make()
        controller.refresh()
        self.assertEqual(controller.install().view, BlockView.INSTALLED_NOW_RUNNING)

    def test_records_current_and_installed_without_duplicates(self):
        controller = self.make()
        controller.refresh()
        controller.install()
        controller.install()
        record = self.records.load()
        self.assertEqual(record.current, self.game)
        self.assertEqual(record.installed, (self.game,))

    def test_installed_keeps_earlier_entries(self):
        earlier = self.root / "以前"
        self.records.save(InstallRecord(current=None, installed=(earlier,)))
        controller = self.make()
        controller.refresh()
        controller.install()
        self.assertEqual(self.records.load().installed, (earlier, self.game))

    def test_not_writable(self):
        controller = self.make()
        controller.refresh()
        with patch.object(desktop_state.addon_install, "copy", return_value=CopyResult.NOT_WRITABLE):
            section = controller.install()
        self.assertEqual(section.view, BlockView.NOT_WRITABLE)
        self.assertEqual(section.game, self.game)
        self.assertEqual(self.records.load().installed, ())

    def test_linked(self):
        controller = self.make()
        controller.refresh()
        with patch.object(desktop_state.addon_install, "copy", return_value=CopyResult.LINKED):
            self.assertEqual(controller.install().view, BlockView.LINKED)

    def test_install_without_game_is_not_found(self):
        self.found = None
        controller = self.make()
        controller.refresh()
        self.assertEqual(controller.install().view, BlockView.NOT_FOUND)

    def test_install_revalidates_game(self):
        controller = self.make()
        controller.refresh()
        (self.game / "_forever_" / "Wow.exe").unlink()
        self.assertEqual(controller.install().view, BlockView.NOT_FOUND)


class RestartNoteTests(unittest.TestCase):
    def test_restart_note_mentions_reload_for_the_settings_page(self):
        for language in UILanguage:
            with self.subTest(language=language.value):
                self.assertIn("/reload", RESTART_NOTE.in_language(language))


class BlockLanguageTests(ControllerTestCase):
    def language_file(self, game=None):
        return (game or self.game) / "_forever_" / "Interface" / "AddOns" / "AzerLator" / LANGUAGE_FILE

    def test_install_writes_the_chosen_language(self):
        controller = self.make()
        controller.refresh()
        controller.install()
        self.assertIn(b'"ja"', self.language_file().read_bytes())

    def test_failed_install_writes_no_language(self):
        controller = self.make()
        controller.refresh()
        with patch.object(desktop_state.addon_install, "copy", return_value=CopyResult.NOT_WRITABLE):
            controller.install()
        self.assertFalse(self.language_file().exists())

    def test_write_language_covers_every_recorded_game(self):
        other = make_game(self.root, "另一个")
        install_files(self.game, self.source)
        install_files(other, self.source)
        self.records.save(InstallRecord(current=other, installed=(self.game,)))
        self.make().write_language(UILanguage.EN)
        for game in (self.game, other):
            self.assertIn(b'"en"', self.language_file(game).read_bytes())

    def test_write_language_never_raises(self):
        with patch.object(desktop_state.addon_install, "write_language_everywhere", side_effect=OSError("denied")):
            self.make().write_language(UILanguage.EN)

    def test_saved_ui_choice_writes_the_language_in_the_background(self):
        written, background = [], []
        choose = writing_block_language(lambda language: True, written.append, background.append)
        self.assertTrue(choose(UILanguage.ZH_HANT))
        self.assertEqual(written, [])
        background[0]()
        self.assertEqual(written, [UILanguage.ZH_HANT])

    def test_unsaved_ui_choice_writes_nothing(self):
        background = []
        choose = writing_block_language(lambda language: False, lambda language: None, background.append)
        self.assertFalse(choose(UILanguage.ZH_HANT))
        self.assertEqual(background, [])


class ChooseTests(ControllerTestCase):
    def setUp(self):
        super().setUp()
        self.other = make_game(self.root, "另一个")

    def test_valid_choice_becomes_current_and_is_recorded(self):
        self.found = None
        controller = self.make()
        controller.refresh()
        section = controller.choose(self.other)
        self.assertEqual(section, BlockSection(BlockView.MISSING, self.other, ""))
        self.assertEqual(self.records.load().current, self.other)

    def test_valid_choice_shows_same(self):
        install_files(self.other, self.source)
        controller = self.make()
        controller.refresh()
        self.assertEqual(controller.choose(self.other).view, BlockView.SAME)

    def test_valid_choice_shows_different(self):
        target = install_files(self.other, self.source)
        (target / "AzerLator.toc").write_bytes(b"old")
        controller = self.make()
        controller.refresh()
        self.assertEqual(controller.choose(self.other).view, BlockView.DIFFERENT)

    def test_choice_inside_game_is_normalized(self):
        controller = self.make()
        controller.refresh()
        self.assertEqual(controller.choose(self.other / "_forever_").game, self.other)

    def test_network_choice_keeps_state_and_sets_hint(self):
        controller = self.make()
        before = controller.refresh()
        section = controller.choose(Path(NETWORK_PATH))
        self.assertEqual(section.view, before.view)
        self.assertEqual(section.game, self.game)
        self.assertEqual(section.hint, words.NETWORK_HINT)
        self.assertEqual(self.records.load().current, None)

    def test_not_game_choice_sets_hint(self):
        empty = self.root / "空"
        empty.mkdir()
        controller = self.make()
        controller.refresh()
        section = controller.choose(empty)
        self.assertEqual(section.hint, words.NOT_GAME_HINT)
        self.assertEqual(section.game, self.game)
        self.assertEqual(controller.section, section)

    def test_hint_on_not_found(self):
        self.found = None
        controller = self.make()
        controller.refresh()
        section = controller.choose(Path(NETWORK_PATH))
        self.assertEqual(section.view, BlockView.NOT_FOUND)
        self.assertEqual(section.game, None)
        self.assertEqual(block_texts(section).result, "")

    def test_rejected_choice_while_searching_counts_as_not_found(self):
        empty = self.root / "空"
        empty.mkdir()
        controller = self.make()
        self.assertEqual(controller.section.view, BlockView.SEARCHING)
        for chosen, hint in ((empty, words.NOT_GAME_HINT), (Path(NETWORK_PATH), words.NETWORK_HINT)):
            with self.subTest(hint=hint):
                section = controller.choose(chosen)
                self.assertEqual(section, BlockSection(BlockView.NOT_FOUND, None, hint))
                self.assertEqual(controller.section, section)

    def test_valid_choice_clears_hint(self):
        controller = self.make()
        controller.refresh()
        controller.choose(Path(NETWORK_PATH))
        self.assertEqual(controller.choose(self.other).hint, "")

    def test_auto_install_stopped_at_not_found_continues_after_choice(self):
        self.found = None
        controller = self.make()
        controller.auto_install = True
        self.assertEqual(controller.refresh().view, BlockView.NOT_FOUND)
        section = controller.choose(self.other)
        self.assertEqual(section.view, BlockView.INSTALLED_NOW)
        self.assertFalse(controller.auto_install)
        self.assertEqual(self.records.load().installed, (self.other,))

    def test_failed_copy_keeps_current_in_records(self):
        self.found = None
        controller = self.make()
        controller.refresh()
        with patch.object(desktop_state.addon_install, "copy", return_value=CopyResult.NOT_WRITABLE):
            controller.auto_install = True
            section = controller.choose(self.other)
        self.assertEqual(section.view, BlockView.NOT_WRITABLE)
        self.assertEqual(self.records.load().current, self.other)
        self.assertEqual(self.records.load().installed, ())

    def test_invalid_choice_does_not_consume_auto_install(self):
        self.found = None
        controller = self.make()
        controller.auto_install = True
        controller.refresh()
        controller.choose(Path(NETWORK_PATH))
        self.assertTrue(controller.auto_install)


class RecheckTests(ControllerTestCase):
    def failed_install(self, controller, result=CopyResult.NOT_WRITABLE):
        controller.refresh()
        with patch.object(desktop_state.addon_install, "copy", return_value=result):
            return controller.install()

    def test_copied_by_hand_gives_same(self):
        controller = self.make()
        self.failed_install(controller)
        install_files(self.game, self.source)
        self.assertEqual(controller.recheck().view, BlockView.SAME)

    def test_copied_by_hand_while_running(self):
        controller = self.make()
        self.failed_install(controller)
        install_files(self.game, self.source)
        self.running = True
        self.assertEqual(controller.recheck().view, BlockView.INSTALLED_NOW_RUNNING)

    def test_still_not_writable_stays(self):
        controller = self.make()
        self.failed_install(controller)
        section = controller.recheck()
        self.assertEqual(section.view, BlockView.NOT_WRITABLE)
        self.assertEqual(section.game, self.game)

    def test_still_linked_stays(self):
        controller = self.make()
        self.failed_install(controller, CopyResult.LINKED)
        with patch.object(desktop_state.addon_install, "compare", return_value=AddonState.LINKED):
            self.assertEqual(controller.recheck().view, BlockView.LINKED)

    def test_partial_copy_stays_in_previous_view(self):
        controller = self.make()
        self.failed_install(controller, CopyResult.LINKED)
        target = install_files(self.game, self.source)
        (target / "AzerLator.tga").unlink()
        self.assertEqual(controller.recheck().view, BlockView.LINKED)

    def test_recheck_revalidates_game(self):
        controller = self.make()
        self.failed_install(controller)
        (self.game / "_forever_" / "Wow.exe").unlink()
        self.assertEqual(controller.recheck().view, BlockView.NOT_FOUND)


class LoggingTests(ControllerTestCase):
    def test_logs_do_not_contain_game_path(self):
        game = make_game(self.root, "某某")
        self.found = game
        controller = self.make()
        with self.assertLogs("azerlator", level="DEBUG") as captured:
            desktop_state.logger.info("检查")
            controller.refresh()
            with patch.object(desktop_state.addon_install, "copy", return_value=CopyResult.NOT_WRITABLE):
                controller.install()
            controller.choose(game)
        for record in captured.records:
            self.assertNotIn("某某", record.getMessage())
            self.assertNotIn(str(game), record.getMessage())


if __name__ == "__main__":
    unittest.main()
