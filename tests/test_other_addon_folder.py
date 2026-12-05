import tempfile
import unittest
from pathlib import Path

from azerlator import addon_install, cleanup
from azerlator.addon_install import (
    AddonState,
    CopyResult,
    InstallRecord,
    InstallRecordStore,
)
from azerlator.languages import UILanguage
from azerlator.runtime import ADDON_FILES

OTHER_ADDON = "AzerLingo"
OTHER_FILES = {
    "AzerLingo.toc": b"## Title: someone else's addon\n",
    "AzerLingo.lua": b"print('someone else')\n",
    "AzerLingo.tga": bytes(range(256)),
    "Language.lua": b"local other = true\n",
    "AzerLingo.lua.azerlingo-tmp": b"left over",
    "Locales/enUS.lua": b"return {}\n",
    "readme.txt": "别人的说明".encode(),
}


def any_drive_is_fixed(letter):
    return True


class FakeRunKey:
    def delete(self):
        return None


def snapshot(folder: Path) -> dict[str, tuple[bytes, int]]:
    return {
        path.relative_to(folder).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in sorted(folder.rglob("*")) if path.is_file()
    }


class OtherAddonFolderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.game = root / "World of Warcraft"
        self.addons = self.game / "_forever_" / "Interface" / "AddOns"
        self.other = self.addons / OTHER_ADDON
        for name, content in OTHER_FILES.items():
            path = self.other / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        (self.game / "_forever_" / "Wow.exe").write_bytes(b"exe")
        self.source = root / "source"
        self.source.mkdir()
        for name in ADDON_FILES:
            (self.source / name).write_bytes(b"first " + name.encode())
        self.data = root / "data"
        self.data.mkdir()
        self.before = snapshot(self.other)

    def assert_other_untouched(self, step):
        self.assertEqual(snapshot(self.other), self.before, step)
        self.assertEqual(
            sorted(path.name for path in self.other.iterdir()),
            sorted({name.split("/")[0] for name in OTHER_FILES}),
            step,
        )

    def test_own_folder_is_not_the_other_addon_folder(self):
        own = addon_install.addon_directory(self.game)

        self.assertEqual(own.parent, self.addons)
        self.assertNotEqual(own.name.lower(), OTHER_ADDON.lower())
        for name in ADDON_FILES:
            self.assertNotIn(OTHER_ADDON.lower(), name.lower())

    def test_install_update_check_and_cleanup_leave_the_other_addon_alone(self):
        own = addon_install.addon_directory(self.game)

        self.assertEqual(
            addon_install.compare(self.game, self.source, is_fixed_drive=any_drive_is_fixed), AddonState.MISSING
        )
        self.assert_other_untouched("check before install")

        self.assertEqual(
            addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed), CopyResult.COPIED
        )
        self.assert_other_untouched("install")
        self.assertTrue(own.is_dir())

        self.assertTrue(addon_install.write_language(self.game, UILanguage.JA, is_fixed_drive=any_drive_is_fixed))
        self.assert_other_untouched("language file")

        for name in ADDON_FILES:
            (self.source / name).write_bytes(b"second " + name.encode())
        self.assertEqual(
            addon_install.compare(self.game, self.source, is_fixed_drive=any_drive_is_fixed), AddonState.DIFFERENT
        )
        self.assert_other_untouched("check before update")
        self.assertEqual(
            addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed), CopyResult.COPIED
        )
        self.assertEqual(
            addon_install.compare(self.game, self.source, is_fixed_drive=any_drive_is_fixed), AddonState.SAME
        )
        self.assert_other_untouched("update")

        records = InstallRecordStore(self.data)
        records.save(InstallRecord(current=self.game, installed=(self.game,)))
        addon_install.write_language_everywhere(records, UILanguage.EN, is_fixed_drive=any_drive_is_fixed)
        self.assert_other_untouched("language file everywhere")

        self.assertTrue(
            cleanup.run(
                delete_data=True, run_key=FakeRunKey(), records=records, data=self.data,
                is_fixed_drive=any_drive_is_fixed,
            )
        )
        self.assert_other_untouched("uninstall cleanup")
        self.assertFalse(own.exists())

    def test_remove_without_an_install_leaves_the_other_addon_alone(self):
        self.assertTrue(addon_install.remove(self.game, is_fixed_drive=any_drive_is_fixed))

        self.assert_other_untouched("remove")
        self.assertFalse(addon_install.write_language(self.game, UILanguage.EN, is_fixed_drive=any_drive_is_fixed))
        self.assert_other_untouched("language file without an install")


if __name__ == "__main__":
    unittest.main()
