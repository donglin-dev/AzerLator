import importlib.util
import struct
import tomllib
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
DESIGN_PAINTS = {
    "#D9AE55",
    "#6E4F1E",
    "#F7EED6",
    "#3A2614",
    "#160E07",
    "#5A3A1E",
    "#000000",
    "url(#sky)",
}


def load_export_icons():
    spec = importlib.util.spec_from_file_location("export_icons", ROOT / "tools/export_icons.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def is_light(pixel):
    r, g, b, a = pixel
    return a > 200 and r > 215 and g > 205 and b > 170


def is_gold(pixel):
    r, g, b, a = pixel
    return a > 200 and 150 < r < 235 and 110 < g < 190 and 40 < b < 110 and r - b > 70


def pixels(image):
    width, height = image.size
    return [image.getpixel((x, y)) for y in range(height) for x in range(width)]


class IconSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.export_icons = load_export_icons()

    def test_source_is_a_256_square_without_text_or_external_files(self):
        root = ET.parse(self.export_icons.SOURCE).getroot()

        self.assertEqual(root.tag, f"{{{SVG_NAMESPACE}}}svg")
        self.assertEqual(root.get("viewBox"), "0 0 256 256")
        local_names = {element.tag.rpartition("}")[2] for element in root.iter()}
        self.assertEqual(local_names & {"text", "image", "style", "script"}, set())

    def test_source_uses_only_the_design_colors(self):
        root = ET.parse(self.export_icons.SOURCE).getroot()

        paints = {
            element.get(attribute)
            for element in root.iter()
            for attribute in ("fill", "stroke", "stop-color")
            if element.get(attribute) is not None
        }

        self.assertLessEqual(paints, DESIGN_PAINTS)

    def test_render_returns_a_square_rgba_image(self):
        for size in (16, 256):
            with self.subTest(size=size):
                image = self.export_icons.render(size)

                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.size, (size, size))

    def test_corners_are_transparent_and_the_frame_is_gold(self):
        image = self.export_icons.render(256)

        self.assertEqual(image.getpixel((0, 0))[3], 0)
        self.assertEqual(image.getpixel((128, 8)), (217, 174, 85, 255))

    def test_sixteen_pixels_still_show_the_road_and_the_mountain(self):
        rendered = pixels(self.export_icons.render(16))

        self.assertGreaterEqual(sum(is_light(pixel) for pixel in rendered), 8)
        self.assertGreaterEqual(sum(is_gold(pixel) for pixel in rendered), 30)


class IconExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.export_icons = load_export_icons()

    def test_ico_holds_exactly_the_five_sizes_as_bitmaps(self):
        data = self.export_icons.ICO_PATH.read_bytes()
        reserved, kind, count = struct.unpack_from("<HHH", data, 0)
        entries = [struct.unpack_from("<BBBBHHII", data, 6 + 16 * index) for index in range(count)]

        self.assertEqual((reserved, kind, count), (0, 1, 5))
        self.assertEqual(
            sorted(entry[0] or 256 for entry in entries), sorted(self.export_icons.ICO_SIZES)
        )
        for width, _height, _colors, _reserved, _planes, bit_count, length, offset in entries:
            with self.subTest(width=width or 256):
                self.assertEqual(bit_count, 32)
                self.assertEqual(data[offset : offset + 4], bytes([0x28, 0, 0, 0]))
                self.assertLessEqual(offset + length, len(data))

    def test_ico_entries_carry_the_transparency_mask(self):
        data = self.export_icons.ICO_PATH.read_bytes()
        count = struct.unpack_from("<H", data, 4)[0]

        for index in range(count):
            width, _, _, _, _, _, length, offset = struct.unpack_from(
                "<BBBBHHII", data, 6 + 16 * index
            )
            size = width or 256
            mask_row_bytes = (size + 31) // 32 * 4
            pixel_bytes = size * size * 4
            alpha = self.export_icons.render(size).getchannel("A")
            with self.subTest(size=size):
                self.assertEqual(struct.unpack_from("<i", data, offset + 8)[0], 2 * size)
                self.assertEqual(length, 40 + pixel_bytes + mask_row_bytes * size)
                mask = data[offset + 40 + pixel_bytes : offset + length]
                for y in range(size):
                    row = mask[(size - 1 - y) * mask_row_bytes :][:mask_row_bytes]
                    masked = [bool(row[x // 8] & (0x80 >> (x % 8))) for x in range(size)]
                    self.assertEqual(masked, [alpha.getpixel((x, y)) == 0 for x in range(size)])

    def test_committed_ico_matches_the_source(self):
        with Image.open(self.export_icons.ICO_PATH) as icon:
            for size in self.export_icons.ICO_SIZES:
                with self.subTest(size=size):
                    self.assertEqual(
                        icon.ico.getimage((size, size)).convert("RGBA").tobytes(),
                        self.export_icons.render(size).tobytes(),
                    )

    def test_addon_texture_is_uncompressed_32_bit_and_a_power_of_two(self):
        header = self.export_icons.ADDON_TEXTURE_PATH.read_bytes()[:18]
        width, height = struct.unpack_from("<HH", header, 12)
        size = self.export_icons.ADDON_TEXTURE_SIZE

        self.assertEqual(header[2], 2)
        self.assertEqual((width, height), (64, 64))
        self.assertEqual(header[16], 32)
        self.assertEqual(size & (size - 1), 0)

    def test_committed_addon_texture_matches_the_source(self):
        with Image.open(self.export_icons.ADDON_TEXTURE_PATH) as texture:
            self.assertEqual(
                texture.convert("RGBA").tobytes(),
                self.export_icons.render(self.export_icons.ADDON_TEXTURE_SIZE).tobytes(),
            )


class IconWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.export_icons = load_export_icons()

    def test_toc_points_at_the_bundled_texture(self):
        toc_lines = (ROOT / "addon/AzerLator/AzerLator.toc").read_text(encoding="utf-8").splitlines()
        texture = self.export_icons.ADDON_TEXTURE_PATH

        self.assertIn(r"## IconTexture: Interface\AddOns\AzerLator\AzerLator", toc_lines)
        self.assertEqual(texture.stem, "AzerLator")
        self.assertEqual(texture.parent, ROOT / "addon/AzerLator")

    def test_every_addon_file_is_packaged(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        packaged = project["tool"]["setuptools"]["data-files"]["share/azerlator/addon/AzerLator"]
        addon_files = {
            path.relative_to(ROOT).as_posix()
            for path in (ROOT / "addon/AzerLator").rglob("*")
            if path.is_file()
        }

        self.assertEqual(set(packaged), addon_files)

    def test_readme_shows_the_icon(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")

        self.assertIn("assets/icon/azerlator.svg", readme)
        self.assertTrue(self.export_icons.SOURCE.is_file())

    def test_source_distribution_carries_what_the_icon_tests_read(self):
        manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8").splitlines()

        for path in (
            self.export_icons.SOURCE,
            self.export_icons.ICO_PATH,
            ROOT / "tools/export_icons.py",
        ):
            with self.subTest(path=path.name):
                self.assertIn(f"include {path.relative_to(ROOT).as_posix()}", manifest)

    def test_readme_install_step_names_every_addon_file(self):
        readme = (ROOT / "docs/development.md").read_text(encoding="utf-8").splitlines()
        install_steps = [line for line in readme if r"Interface\AddOns\AzerLator" in line and "copy" in line]

        self.assertEqual(len(install_steps), 1)
        for path in (ROOT / "addon/AzerLator").iterdir():
            with self.subTest(file=path.name):
                self.assertIn(f"`{path.name}`", install_steps[0])


if __name__ == "__main__":
    unittest.main()
