import hashlib
import json
import re
import unittest
from pathlib import Path

from azerlator import autostart, cli, runtime, single_instance
from azerlator.languages import UILanguage

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "packaging/installer.iss"
LANGUAGE_SOURCE_PATH = ROOT / "packaging/language-files.source.md"
INNO_SETUP_PATH = ROOT / "packaging/inno-setup.json"
LANGUAGE_FILES = {
    "english": ("Default.isl", "Files/Default.isl", "f2bbf8236200fd41919ac9cfde05841066ae4194deb36d06dc9445fdef99883b"),
    "chinesesimplified": (
        "ChineseSimplified.isl", "Files/Languages/ChineseSimplified.isl",
        "e0b0b350e2245f3c5e65586dfe43d574f6e7f06f2261149aba284954b3fc9a8d",
    ),
    "chinesetraditional": (
        "ChineseTraditional.isl", "Files/Languages/ChineseTraditional.isl",
        "031684fc769259291fd563338b5abe20b7753c88ab5a2976b83a80788deb8455",
    ),
    "japanese": (
        "Japanese.isl", "Files/Languages/Japanese.isl",
        "4b5b3343eaf1a04c768979e92648e9080b2d0888f187c7a4300cc7ac89b2fc22",
    ),
}
PROGRAM_LANGUAGES = {"chinesesimplified": "zh-Hans", "chinesetraditional": "zh-Hant", "japanese": "ja", "english": "en"}
BUILT_IN_MESSAGES = {"CreateDesktopIcon", "AdditionalIcons"}
UTF8_BOM = b"\xef\xbb\xbf"
RELOAD_HINT = "游戏正在运行时，请在聊天框输入 /reload，色块才会消失。"
FINISHED_OPENING = "AzerLator 已卸载。"
FINISHED_LOCATIONS = (
    r"游戏里的色块文件在游戏目录的 _forever_\Interface\AddOns\AzerLator 文件夹；"
    r"色块的大小和位置设置在游戏目录的 _forever_\WTF 文件夹下名为 AzerLator.lua 的文件里，需要时请手动删除。"
)
ADDON_REMOVED = "已删除能找到的色块文件。"
OLD_ADDON_REMOVED = "色块文件已由卸载程序删除。"
CLEANUP_INCOMPLETE = (
    r"这次没能自动清理完：请手动删除游戏目录里的 _forever_\Interface\AddOns\AzerLator 文件夹；"
    "如果开启过开机自动启动，请在任务管理器的「启动应用」里确认 AzerLator 已不在列表中。"
)
DATA_KEPT = r"设置、API Key、日志、翻译历史和用量统计保留在 %LOCALAPPDATA%\AzerLator。"
DATA_DELETED = "设置、API Key、日志、翻译历史和用量统计已删除。"
DATA_MAYBE_LEFT = r"设置、API Key、日志、翻译历史和用量统计可能没有删除干净，请检查并手动删除 %LOCALAPPDATA%\AzerLator 文件夹。"
API_KEY_HINT = "不再使用时，请到提供 API Key 的服务商后台删除这个 API Key。"
GITATTRIBUTES_PATH = ROOT / ".gitattributes"
SAME_VERSION_QUESTION = "FmtMessage(CustomMessage('SameVersionQuestion'), [Installed])"
NEWER_VERSION_NOTICE = "FmtMessage(CustomMessage('NewerVersionNotice'), [Installed, '{#AppVersion}'])"
SIMPLIFIED_TEXT = {
    "LaunchProgram": "启动 AzerLator 并安装游戏里的色块",
    "SameVersionQuestion": "AzerLator %1 已经安装。要重新安装吗？",
    "NewerVersionNotice": "这台电脑上已经安装了更新的 AzerLator %1。这个安装程序是 %2，不会安装。",
    "FixedLocation": "AzerLator 只能安装到固定的位置，不支持更改安装位置。",
    "UninstallTitle": "卸载 AzerLator",
    "DataQuestion": "是否同时删除设置、API Key、日志、翻译历史和用量统计？",
    "KeepData": "保留",
    "DeleteData": "删除",
    "ContinueButton": "继续",
    "CancelButton": "取消",
    "Uninstalled": FINISHED_OPENING,
    "BlockLocations": FINISHED_LOCATIONS,
    "CleanupIncomplete": CLEANUP_INCOMPLETE,
    "BlockRemoved": ADDON_REMOVED,
    "DataKept": DATA_KEPT,
    "DataMaybeLeft": DATA_MAYBE_LEFT,
    "DataDeleted": DATA_DELETED,
    "ReloadHint": RELOAD_HINT,
    "ApiKeyHint": API_KEY_HINT,
}
FINISHED_ORDER = (
    "Uninstalled", "BlockLocations", "CleanupIncomplete", "BlockRemoved", "DataKept", "DataMaybeLeft", "DataDeleted",
    "ReloadHint", "ApiKeyHint",
)
EAST_ASIAN = re.compile("[\u2e80-\u9fff\uac00-\ud7af\uff00-\uffef]")


def script_text():
    return SCRIPT_PATH.read_bytes().removeprefix(UTF8_BOM).decode("utf-8").replace("\r\n", "\n")


def sections(text):
    result = {}
    current = None
    for line in text.splitlines():
        header = re.fullmatch(r"\[(\w+)\]", line.strip())
        if header:
            current = header.group(1)
            result.setdefault(current, [])
        elif current is not None and line.strip():
            result[current].append(line.strip())
    return result


def custom_messages(text):
    result = {}
    for line in sections(text)["CustomMessages"]:
        key, value = line.split("=", 1)
        language, name = key.split(".", 1)
        result.setdefault(name, {})[language] = value
    return result


def message(name):
    return f"CustomMessage('{name}')"


def setup_directives(text):
    return dict(line.split("=", 1) for line in sections(text)["Setup"])


def routine_body(text, header):
    match = re.search(rf"^{re.escape(header)}.*?^end;$", text, re.MULTILINE | re.DOTALL)
    if match is None:
        raise AssertionError(f"找不到 {header}")
    return match.group(0)


def branch_body(text, step):
    match = re.search(rf"if CurUninstallStep = {step} then\s*begin(.*?)^  end;", text, re.MULTILINE | re.DOTALL)
    if match is None:
        raise AssertionError(f"找不到 {step} 分支")
    return match.group(1)


class InstallerSetupTests(unittest.TestCase):
    def setUp(self):
        self.text = script_text()
        self.setup = setup_directives(self.text)

    def test_file_is_utf8_with_bom(self):
        self.assertTrue(SCRIPT_PATH.read_bytes().startswith(UTF8_BOM))

    def test_installs_without_elevation_into_the_fixed_user_directory(self):
        self.assertEqual(self.setup["PrivilegesRequired"], "lowest")
        self.assertNotIn("PrivilegesRequiredOverridesAllowed", self.text)
        self.assertIn('#define InstallDir "{localappdata}\\Programs\\AzerLator"', self.text.splitlines())
        self.assertEqual(self.setup["DefaultDirName"], "{#InstallDir}")
        self.assertEqual(self.setup["DisableDirPage"], "yes")
        self.assertEqual(self.setup["UsePreviousAppDir"], "no")
        self.assertEqual(self.setup["DisableProgramGroupPage"], "yes")

    def test_app_identity_and_appearance(self):
        self.assertRegex(self.setup["AppId"], r"^\{\{[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}\}$")
        self.assertEqual(self.setup["AppName"], "AzerLator")
        self.assertEqual(self.setup["AppMutex"], "AzerLator.Instance")
        self.assertEqual(self.setup["SetupIconFile"], r"..\assets\icon\azerlator.ico")
        self.assertEqual(self.setup["UninstallDisplayIcon"], r"{app}\AzerLator.exe")
        self.assertEqual(self.setup["Compression"], "lzma2")
        self.assertEqual(self.setup["WizardStyle"], "modern")
        self.assertTrue((SCRIPT_PATH.parent / self.setup["SetupIconFile"]).is_file())

    def test_version_and_paths_come_from_the_compiler_command_line(self):
        self.assertEqual(self.setup["AppVersion"], "{#AppVersion}")
        self.assertEqual(self.setup["OutputDir"], "{#OutputDir}")
        self.assertEqual(self.setup["OutputBaseFilename"], "{#OutputBaseFilename}")
        for name in ("AppVersion", "SourceDir", "OutputDir", "OutputBaseFilename"):
            with self.subTest(name=name):
                self.assertRegex(self.text, rf"#ifndef {name}\s*\n\s*#error ")

    def test_no_version_number_is_written_in_the_script(self):
        self.assertIsNone(re.search(r"\d+\.\d+\.\d+", self.text))

    def test_four_languages_come_from_the_committed_files_with_english_as_the_fallback(self):
        self.assertEqual(
            sections(self.text)["Languages"],
            [f'Name: "{name}"; MessagesFile: "{LANGUAGE_FILES[name][0]}"' for name in LANGUAGE_FILES],
        )
        self.assertEqual(next(iter(LANGUAGE_FILES)), "english")
        self.assertNotIn("compiler:", self.text)

    def test_setup_asks_for_the_language_and_preselects_the_windows_language(self):
        self.assertEqual(self.setup["ShowLanguageDialog"], "yes")
        self.assertEqual(self.setup["LanguageDetectionMethod"], "uilanguage")
        self.assertEqual(self.setup["UsePreviousLanguage"], "yes")

    def test_nothing_is_elevated_or_scheduled(self):
        for forbidden in ("HKLM", "HKEY_LOCAL_MACHINE", "runascurrentuser", "schtasks", "PrivilegesRequired=admin"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden.lower(), self.text.lower())
        self.assertNotIn("runas", self.text.lower().replace("runasoriginaluser", ""))

    def test_no_registry_section_and_no_whole_directory_deletion(self):
        self.assertNotIn("Registry", sections(self.text))
        self.assertNotIn("DelTree(", self.text)

    def test_files_come_only_from_the_pyinstaller_output(self):
        self.assertEqual(
            sections(self.text)["Files"],
            ['Source: "{#SourceDir}\\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs'],
        )

    def test_install_and_uninstall_delete_only_the_program_subdirectories(self):
        for name in ("InstallDelete", "UninstallDelete"):
            lines = sections(self.text)[name]
            with self.subTest(section=name):
                self.assertEqual(len(lines), 2 if name == "InstallDelete" else 3)
                for line in lines[:2]:
                    self.assertRegex(line, r'^Type: filesandordirs; Name: "\{app\}\\(_internal|addon)"$')

    def test_uninstall_deletes_the_language_note_written_by_setup(self):
        self.assertEqual(
            sections(self.text)["UninstallDelete"][2],
            'Type: files; Name: "{app}' + chr(92) + runtime.INSTALL_LANGUAGE_FILE + '"',
        )

    def test_start_menu_shortcut_and_optional_unchecked_desktop_shortcut(self):
        all_sections = sections(self.text)
        icons = all_sections["Icons"]
        self.assertIn('Name: "{autoprograms}\\AzerLator"; Filename: "{app}\\AzerLator.exe"', icons)
        self.assertIn('Name: "{autodesktop}\\AzerLator"; Filename: "{app}\\AzerLator.exe"; Tasks: desktopicon', icons)
        self.assertEqual(len(all_sections["Tasks"]), 1)
        self.assertIn("Flags: unchecked", all_sections["Tasks"][0])

    def test_finished_page_launches_the_addon_install_as_the_original_user(self):
        run = sections(self.text)["Run"]
        self.assertEqual(len(run), 1)
        self.assertIn('Filename: "{app}\\AzerLator.exe"; Parameters: "--install-addon"', run[0])
        self.assertIn('Description: "{cm:LaunchProgram}"', run[0])
        flags = re.search(r"Flags: (.*)$", run[0]).group(1).split()
        self.assertEqual(set(flags), {"nowait", "postinstall", "skipifsilent", "runasoriginaluser"})

    def test_player_text_avoids_internal_terms(self):
        player_text = "\n".join(sections(self.text)["CustomMessages"]).lower()
        for word in ("插件", "桌面程序", "外掛", "桌面程式", "アドオン", "デスクトップ", "add-on", "desktop program"):
            with self.subTest(word=word):
                self.assertNotIn(word, player_text)

    def test_script_has_no_comments(self):
        for line in self.text.splitlines():
            with self.subTest(line=line):
                self.assertFalse(line.lstrip().startswith((";", "//")))
        code = self.text.split("[Code]", 1)[1]
        self.assertNotIn("//", code)
        self.assertNotIn("(*", code)
        self.assertIsNone(re.search(r"\{(?![\w#])", code))


class InstallerCodeTests(unittest.TestCase):
    def setUp(self):
        self.text = script_text()

    def test_command_line_options_are_used(self):
        for option in ("--install-addon", "--quit", "--uninstall-cleanup", "--delete-data"):
            with self.subTest(option=option):
                self.assertIn(option, self.text)

    def test_every_command_line_option_in_the_script_is_accepted_by_the_program(self):
        options = set(re.findall(r"(?<![\w-])--[a-z][a-z-]*", self.text))
        self.assertEqual(options, {"--install-addon", "--quit", "--uninstall-cleanup", "--delete-data"})
        for option in sorted(options):
            with self.subTest(option=option):
                self.assertIn(option, cli.FLAG_FIELDS)

    def test_app_mutex_is_the_program_instance_mutex(self):
        self.assertEqual(single_instance.MUTEX_NAME, "Local\\" + setup_directives(self.text)["AppMutex"])

    def test_run_value_deleted_by_uninstall_is_the_program_autostart_value(self):
        calls = re.findall(r"RegDeleteValue\(HKEY_CURRENT_USER, '([^']*)', '([^']*)'\)", self.text)
        self.assertEqual(calls, [(autostart.RUN_KEY, autostart.VALUE_NAME)])

    def test_code_only_reads_the_registry_or_deletes_the_run_value(self):
        code = self.text.split("[Code]", 1)[1]
        self.assertEqual(set(re.findall(r"\b(Reg\w+)\s*\(", code)), {"RegDeleteValue", "RegQueryStringValue"})

    def test_installed_version_is_read_from_the_current_user_uninstall_entry(self):
        app_id = setup_directives(self.text)["AppId"].removeprefix("{")
        key = f"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{app_id}_is1"
        calls = re.findall(r"RegQueryStringValue\((\w+), '([^']*)', '([^']*)', (\w+)\)", self.text)
        self.assertEqual([call[:3] for call in calls], [("HKEY_CURRENT_USER", key, "DisplayVersion")])

    def test_only_plain_three_number_versions_count_as_installed(self):
        installed = routine_body(self.text, "function InstalledVersion")
        self.assertIn("IsPlainVersion(Version)", installed)
        plain = routine_body(self.text, "function IsPlainVersion")
        self.assertIn("Dots = 2", plain)
        self.assertIn("(Text[Index] < '0') or (Text[Index] > '9')", plain)

    def test_versions_are_compared_as_numbers_by_inno_setup(self):
        allowed = routine_body(self.text, "function InstallAllowed")
        self.assertIn("StrToVersion(Installed, InstalledPacked)", allowed)
        self.assertIn("StrToVersion('{#AppVersion}', OwnPacked)", allowed)
        self.assertIn("ComparePackedVersion(InstalledPacked, OwnPacked)", allowed)
        self.assertNotIn("CompareStr", allowed)
        self.assertNotIn("CompareText", allowed)

    def test_same_version_asks_with_no_as_the_default_and_silent_setup_says_no(self):
        allowed = routine_body(self.text, "function InstallAllowed")
        self.assertEqual(self.text.count(SAME_VERSION_QUESTION), 1)
        self.assertIn(
            f"SuppressibleMsgBox({SAME_VERSION_QUESTION}, mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES",
            allowed,
        )
        self.assertRegex(allowed, r"if WizardSilent then\s+Result := False\s+else\s+Result := SuppressibleMsgBox\(")

    def test_newer_installed_version_is_reported_and_setup_stops(self):
        allowed = routine_body(self.text, "function InstallAllowed")
        self.assertEqual(self.text.count(NEWER_VERSION_NOTICE), 1)
        notice = allowed.index(NEWER_VERSION_NOTICE)
        self.assertIn(f"SuppressibleMsgBox({NEWER_VERSION_NOTICE}, mbInformation, MB_OK, IDOK);", allowed)
        self.assertIn("Result := False;", allowed[notice:])

    def test_silent_setup_stops_for_a_newer_installed_version_without_a_message(self):
        allowed = routine_body(self.text, "function InstallAllowed")
        newer = allowed[allowed.index("else if Order > 0 then") :]
        self.assertRegex(
            newer,
            r"begin\s+if not WizardSilent then\s+SuppressibleMsgBox\(" + re.escape(NEWER_VERSION_NOTICE)
            + r", mbInformation, MB_OK, IDOK\);\s+Result := False;\s+end;",
        )

    def test_version_check_comes_before_asking_the_running_program_to_quit(self):
        initialize = routine_body(self.text, "function InitializeSetup")
        self.assertRegex(
            initialize,
            r"begin\s+Result := InstallAllowed;\s+if Result then\s+QuitRunningProgram\(",
        )

    def test_setup_refuses_any_other_install_directory_before_doing_anything(self):
        prepare = routine_body(self.text, "function PrepareToInstall")
        comparison = "if CompareText(ExpandConstant('{app}'), ExpandConstant('{#InstallDir}')) <> 0 then"
        self.assertIn(comparison, prepare)
        statements = prepare.split("\nbegin\n", 1)[1]
        self.assertTrue(statements.lstrip().startswith(comparison), statements)
        refusal = statements[: statements.index("QuitRunningProgram")]
        self.assertIn(f"Result := {message('FixedLocation')};", refusal)
        self.assertIn("exit;", refusal)
        self.assertEqual(self.text.count(message("FixedLocation")), 1)

    def test_every_exec_hides_the_window_and_waits(self):
        calls = re.findall(r"Exec\((.*?)\)", self.text, re.DOTALL)
        self.assertGreater(len(calls), 0)
        for call in calls:
            with self.subTest(call=call):
                self.assertIn("SW_HIDE", call)
                self.assertIn("ewWaitUntilTerminated", call)

    def test_setup_asks_the_running_program_to_quit_before_installing(self):
        self.assertIn("QuitRunningProgram", routine_body(self.text, "function PrepareToInstall"))
        self.assertIn("QuitRunningProgram", routine_body(self.text, "function InitializeSetup"))

    def test_uninstall_quits_before_the_mutex_check_and_cleans_up_after_confirmation(self):
        initialize = routine_body(self.text, "function InitializeUninstall")
        self.assertNotIn("--uninstall-cleanup", initialize)
        self.assertNotIn("RunCleanup", initialize)
        self.assertIn("QuitRunningProgram", branch_body(self.text, "usAppMutexCheck"))
        uninstall = branch_body(self.text, "usUninstall")
        self.assertIn("RunCleanup", uninstall)
        self.assertIn(
            "RegDeleteValue(HKEY_CURRENT_USER, 'Software\\Microsoft\\Windows\\CurrentVersion\\Run', 'AzerLator')",
            uninstall,
        )

    def test_silent_uninstall_keeps_data_and_shows_nothing(self):
        initialize = routine_body(self.text, "function InitializeUninstall")
        self.assertIn("UninstallSilent", initialize)
        self.assertIn("not UninstallSilent", branch_body(self.text, "usPostUninstall"))

    def test_data_question_has_no_default(self):
        question = routine_body(self.text, "function ShowDataQuestion")
        for target, name in (
            ("Form.Caption", "UninstallTitle"), ("Question.Text", "DataQuestion"), ("KeepButton.Caption", "KeepData"),
            ("DeleteButton.Caption", "DeleteData"), ("ContinueButton.Caption", "ContinueButton"),
            ("CancelButton.Caption", "CancelButton"),
        ):
            with self.subTest(target=target):
                self.assertIn(f"{target} := {message(name)};", question)
        self.assertEqual(self.text.count("KeepButton.Checked := False;"), 1)
        self.assertEqual(self.text.count("DeleteButton.Checked := False;"), 1)
        self.assertNotIn("Checked := True", self.text)
        self.assertIn("ContinueButton.Enabled := False;", self.text)
        self.assertIn("ContinueButton.Default := False;", self.text)
        self.assertIn("CancelButton.Default := False;", self.text)
        self.assertIn("CancelButton.Cancel := True;", self.text)
        self.assertNotIn("Default := True", self.text)

    def test_initial_focus_is_on_the_read_only_question_text(self):
        self.assertIn("Form.ActiveControl := Question;", self.text)
        self.assertIn("Question := TNewMemo.Create(Form);", self.text)
        self.assertIn("Question.ReadOnly := True;", self.text)
        self.assertIn("Question.TabStop := True;", self.text)
        self.assertIn("Question.TabOrder := 0;", self.text)

    def test_choosing_either_option_enables_continue(self):
        self.assertIn("KeepButton.OnClick := @ChoiceClick;", self.text)
        self.assertIn("DeleteButton.OnClick := @ChoiceClick;", self.text)
        self.assertIn("ContinueButton.Enabled := True;", routine_body(self.text, "procedure ChoiceClick"))

    def test_finished_message_is_built_in_order_from_the_fixed_sentences(self):
        body = routine_body(self.text, "function FinishedMessage")
        sentences = [message(name) for name in FINISHED_ORDER]
        for sentence in sentences:
            with self.subTest(sentence=sentence):
                self.assertEqual(self.text.count(sentence), 1)
                self.assertIn(sentence, body)
        positions = [body.index(sentence) for sentence in sentences]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("MsgBox(FinishedMessage, mbInformation, MB_OK);", self.text)

    def test_addon_removed_sentence_only_claims_the_files_that_were_found(self):
        self.assertEqual(custom_messages(self.text)["BlockRemoved"]["chinesesimplified"], ADDON_REMOVED)
        self.assertNotIn(OLD_ADDON_REMOVED, self.text)

    def test_addon_removed_is_said_only_when_cleanup_succeeded(self):
        self.assertRegex(
            routine_body(self.text, "function FinishedMessage"),
            r"\n  if CleanupFailed then\n"
            rf"    Result := Result \+ ParagraphBreak \+ {re.escape(message('CleanupIncomplete'))}\n"
            r"  else\n"
            rf"    Result := Result \+ ParagraphBreak \+ {re.escape(message('BlockRemoved'))};\n",
        )

    def test_data_sentence_depends_on_the_choice_and_the_cleanup_result(self):
        self.assertRegex(
            routine_body(self.text, "function FinishedMessage"),
            r"\n  if not DeleteData then\n"
            rf"    Result := Result \+ ParagraphBreak \+ {re.escape(message('DataKept'))}\n"
            r"  else if CleanupFailed then\n"
            rf"    Result := Result \+ ParagraphBreak \+ {re.escape(message('DataMaybeLeft'))}\n"
            r"  else\n"
            rf"    Result := Result \+ ParagraphBreak \+ {re.escape(message('DataDeleted'))};\n",
        )

    def test_failed_program_runs_are_logged_with_the_reason(self):
        quit_routine = routine_body(self.text, "procedure QuitRunningProgram")
        cleanup = routine_body(self.text, "procedure RunCleanup")
        self.assertIn("Log('AzerLator.exe --quit could not run: ' + SysErrorMessage(ResultCode))", quit_routine)
        self.assertIn("Log('AzerLator.exe --quit exit code ' + IntToStr(ResultCode))", quit_routine)
        self.assertIn("Log('AzerLator.exe ' + Parameters + ' could not run: ' + SysErrorMessage(ResultCode))", cleanup)
        self.assertIn("Log('AzerLator.exe ' + Parameters + ' exit code ' + IntToStr(ResultCode))", cleanup)


class InstallerTextTests(unittest.TestCase):
    def setUp(self):
        self.text = script_text()
        self.messages = custom_messages(self.text)

    def test_every_message_is_written_in_all_four_languages(self):
        self.assertEqual(set(self.messages), set(SIMPLIFIED_TEXT))
        for name, by_language in self.messages.items():
            with self.subTest(name=name):
                self.assertEqual(list(by_language), list(LANGUAGE_FILES))
                for value in by_language.values():
                    self.assertTrue(value.strip())
                    self.assertEqual(value, value.strip())

    def test_placeholders_match_in_every_language(self):
        for name, by_language in self.messages.items():
            found = {language: sorted(re.findall(r"%[0-9A-Za-z]+%?", value)) for language, value in by_language.items()}
            with self.subTest(name=name):
                self.assertEqual(len({tuple(items) for items in found.values()}), 1, found)
                self.assertNotIn("%n", "".join(by_language.values()))

    def test_simplified_chinese_text_is_unchanged(self):
        for name, expected in SIMPLIFIED_TEXT.items():
            with self.subTest(name=name):
                self.assertEqual(self.messages[name]["chinesesimplified"], expected)

    def test_english_text_has_no_east_asian_characters_and_the_others_do(self):
        for name, by_language in self.messages.items():
            with self.subTest(name=name):
                self.assertIsNone(EAST_ASIAN.search(by_language["english"]))
                for language in ("chinesesimplified", "chinesetraditional", "japanese"):
                    self.assertIsNotNone(EAST_ASIAN.search(by_language[language]), language)

    def test_player_text_is_written_only_in_the_message_table(self):
        outside = []
        current = None
        for line in self.text.split("[Setup]", 1)[1].splitlines():
            header = re.fullmatch(r"\[(\w+)\]", line.strip())
            if header:
                current = header.group(1)
            elif current != "CustomMessages" and EAST_ASIAN.search(line):
                outside.append(line)
        self.assertEqual(outside, [])

    def test_every_message_is_used_and_every_used_message_exists(self):
        used = set(re.findall(r"CustomMessage\('(\w+)'\)", self.text)) | set(re.findall(r"\{cm:(\w+)\}", self.text))
        self.assertEqual(used - BUILT_IN_MESSAGES, set(self.messages))


class InstallerLanguageHandOverTests(unittest.TestCase):
    def setUp(self):
        self.text = script_text()

    def test_each_installer_language_maps_to_a_program_language(self):
        body = routine_body(self.text, "function ProgramLanguage")
        pairs = dict(re.findall(r"ActiveLanguage = '(\w+)' then\s+Result := '([\w-]+)'", body))
        fallback = re.search(r"else\s+Result := '([\w-]+)';\s+end;$", body).group(1)
        self.assertEqual({**pairs, "english": fallback}, PROGRAM_LANGUAGES)
        self.assertEqual(set(PROGRAM_LANGUAGES.values()), {language.value for language in UILanguage})
        self.assertEqual(set(PROGRAM_LANGUAGES), set(LANGUAGE_FILES))

    def test_chosen_language_is_written_next_to_the_program_after_the_files_are_installed(self):
        step = routine_body(self.text, "procedure CurStepChanged")
        self.assertIn("if CurStep = ssPostInstall then", step)
        self.assertIn(
            "SaveStringToFile(ExpandConstant('{app}" + chr(92) + runtime.INSTALL_LANGUAGE_FILE + "'), ProgramLanguage, False)",
            step,
        )
        self.assertEqual(self.text.count("SaveStringToFile("), 1)

    def test_setup_does_not_touch_the_settings_file(self):
        rest = self.text.replace('#define InstallDir "{localappdata}', "")
        for name in ("settings.json", "{localappdata}", "SaveStringsToFile", "LoadStringFromFile", "LoadStringsFromFile"):
            with self.subTest(name=name):
                self.assertNotIn(name, rest)


class LanguageFileTests(unittest.TestCase):
    def test_language_files_are_the_unmodified_official_copies(self):
        for name, (file_name, _source, sha256) in LANGUAGE_FILES.items():
            with self.subTest(name=name):
                self.assertEqual(hashlib.sha256((ROOT / "packaging" / file_name).read_bytes()).hexdigest(), sha256)

    def test_git_keeps_the_exact_bytes_of_the_inno_setup_files(self):
        lines = GITATTRIBUTES_PATH.read_text(encoding="utf-8").splitlines()
        for file_name, _source, _sha256 in LANGUAGE_FILES.values():
            self.assertIn(f"packaging/{file_name} -text", lines)
        self.assertIn("packaging/installer.iss -text", lines)

    def test_language_file_sources_are_documented(self):
        source = LANGUAGE_SOURCE_PATH.read_text(encoding="utf-8")
        for _file_name, path, sha256 in LANGUAGE_FILES.values():
            for text in (f"https://raw.githubusercontent.com/jrsoftware/issrc/is-7_1_1/{path}", sha256):
                with self.subTest(text=text):
                    self.assertIn(text, source)
        for text in ("2527da77ff7983514f535d19391a748c5d898336", "https://github.com/jrsoftware/issrc/blob/is-7_1_1/license.txt"):
            with self.subTest(text=text):
                self.assertIn(text, source)


class InnoSetupPinTests(unittest.TestCase):
    def test_pinned_inno_setup_release(self):
        pin = json.loads(INNO_SETUP_PATH.read_text(encoding="utf-8"))
        self.assertEqual(
            pin,
            {
                "version": "7.1.1",
                "file_name": "innosetup-7.1.1-x64.exe",
                "url": "https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-7.1.1-x64.exe",
                "sha256": "8a5a6711c3766a6e5fb74f280ba0e3551e719ce94538d901fdbd1f8f9920b3f0",
                "size": 14336568,
                "signer": "Pyrsys B.V.",
                "download_page": "https://jrsoftware.org/isdl.php",
                "verification_page": "https://jrsoftware.org/isdl-verify.php",
                "signature_file": "https://files.jrsoftware.org/is/7/innosetup-7.1.1-x64.exe.issig",
            },
        )


if __name__ == "__main__":
    unittest.main()
