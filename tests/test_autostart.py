import unittest
from pathlib import Path
from unittest import mock

from azerlator import autostart

EXECUTABLE = Path(r"C:\A B\AzerLator.exe")


class MemoryRunKey:
    def __init__(self, value=None):
        self.value = value

    def read(self):
        return self.value

    def write(self, value):
        self.value = value

    def delete(self):
        self.value = None


class CommandLineTests(unittest.TestCase):
    def test_path_is_quoted_and_followed_by_background_flag(self):
        self.assertEqual(
            autostart.command_line(EXECUTABLE),
            r'"C:\A B\AzerLator.exe" --background',
        )


class IsEnabledTests(unittest.TestCase):
    def test_missing_value_is_disabled(self):
        self.assertFalse(autostart.is_enabled(MemoryRunKey(), EXECUTABLE))

    def test_other_path_is_disabled(self):
        key = MemoryRunKey(r'"D:\Old\AzerLator.exe" --background')
        self.assertFalse(autostart.is_enabled(key, EXECUTABLE))

    def test_missing_background_flag_is_disabled(self):
        key = MemoryRunKey(r'"C:\A B\AzerLator.exe"')
        self.assertFalse(autostart.is_enabled(key, EXECUTABLE))

    def test_matching_value_ignoring_case_is_enabled(self):
        key = MemoryRunKey(r'"c:\a b\azerlator.EXE" --BACKGROUND')
        self.assertTrue(autostart.is_enabled(key, EXECUTABLE))


class SetEnabledTests(unittest.TestCase):
    def test_enable_writes_value_and_reads_back_enabled(self):
        key = MemoryRunKey()
        autostart.set_enabled(key, EXECUTABLE, True)
        self.assertTrue(autostart.is_enabled(key, EXECUTABLE))

    def test_enable_overwrites_old_value(self):
        key = MemoryRunKey(r'"D:\Old\AzerLator.exe" --background')
        autostart.set_enabled(key, EXECUTABLE, True)
        self.assertEqual(key.value, autostart.command_line(EXECUTABLE))

    def test_disable_twice_does_not_raise(self):
        key = MemoryRunKey(autostart.command_line(EXECUTABLE))
        autostart.set_enabled(key, EXECUTABLE, False)
        autostart.set_enabled(key, EXECUTABLE, False)
        self.assertIsNone(key.value)
        self.assertFalse(autostart.is_enabled(key, EXECUTABLE))


class SourceTests(unittest.TestCase):
    def test_source_never_touches_local_machine_hive(self):
        source = Path(autostart.__file__).read_text(encoding="utf-8")
        self.assertNotIn("HKEY_LOCAL_MACHINE", source)


class WindowsRunKeyTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(autostart, "winreg")
        self.winreg = patcher.start()
        self.addCleanup(patcher.stop)
        self.winreg.HKEY_CURRENT_USER = "HKCU"
        self.winreg.KEY_SET_VALUE = 2
        self.winreg.KEY_QUERY_VALUE = 1
        self.winreg.REG_SZ = 1
        self.handle = self.winreg.OpenKey.return_value.__enter__.return_value
        self.winreg.CreateKeyEx.return_value.__enter__.return_value = self.handle

    def test_read_returns_stored_string(self):
        self.winreg.QueryValueEx.return_value = ("stored", 1)
        self.assertEqual(autostart.WindowsRunKey().read(), "stored")
        self.winreg.QueryValueEx.assert_called_once_with(self.handle, "AzerLator")
        self.assertEqual(self.winreg.OpenKey.call_args.args[:2], ("HKCU", autostart.RUN_KEY))

    def test_read_returns_none_when_value_missing(self):
        self.winreg.QueryValueEx.side_effect = FileNotFoundError
        self.assertIsNone(autostart.WindowsRunKey().read())

    def test_read_returns_none_when_key_missing(self):
        self.winreg.OpenKey.side_effect = FileNotFoundError
        self.assertIsNone(autostart.WindowsRunKey().read())

    def test_read_raises_other_os_errors(self):
        self.winreg.QueryValueEx.side_effect = PermissionError
        with self.assertRaises(OSError):
            autostart.WindowsRunKey().read()

    def test_write_stores_reg_sz_under_current_user(self):
        autostart.WindowsRunKey().write("cmd")
        self.assertEqual(self.winreg.CreateKeyEx.call_args.args[:2], ("HKCU", autostart.RUN_KEY))
        self.winreg.SetValueEx.assert_called_once_with(self.handle, "AzerLator", 0, 1, "cmd")

    def test_write_raises_os_errors(self):
        self.winreg.SetValueEx.side_effect = PermissionError
        with self.assertRaises(OSError):
            autostart.WindowsRunKey().write("cmd")

    def test_delete_removes_named_value(self):
        autostart.WindowsRunKey().delete()
        self.winreg.DeleteValue.assert_called_once_with(self.handle, "AzerLator")

    def test_delete_ignores_missing_value(self):
        self.winreg.DeleteValue.side_effect = FileNotFoundError
        autostart.WindowsRunKey().delete()

    def test_delete_ignores_missing_key(self):
        self.winreg.OpenKey.side_effect = FileNotFoundError
        autostart.WindowsRunKey().delete()

    def test_delete_raises_other_os_errors(self):
        self.winreg.DeleteValue.side_effect = PermissionError
        with self.assertRaises(OSError):
            autostart.WindowsRunKey().delete()


if __name__ == "__main__":
    unittest.main()
