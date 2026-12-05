import os
import re
import struct
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THIRD_PARTY_TEXT = (
    "packaging/ChineseSimplified.isl",
    "packaging/ChineseTraditional.isl",
    "packaging/Japanese.isl",
    "packaging/Default.isl",
    "packaging/licenses/",
    "src/azerlingo/fonts/OFL.txt",
)
PLACEHOLDER_USERS = frozenset({"%USERNAME%", "someone", "Player", "Public", "Default", "名字", "user", "name"})
ALLOWED_EMAILS = frozenset({"user@api.deepseek.com", "secret@api.deepseek.com"})
PLACEHOLDER_EMAILS = re.compile(
    r"@(?:[A-Za-z0-9-]+\.)*example$|@users\.noreply\.github\.com$|^noreply@github\.com$|^noreply@anthropic\.com$"
)
ALLOWED_KEY_LOOKALIKES = frozenset({
    "sk-proj-registeredSecret0123456789",
    "sk-unregisteredKeyABCDEFGHIJ0123",
})
GENERIC_ACCOUNT_NAMES = frozenset({
    "user", "admin", "administrator", "test", "tester", "runner", "runneradmin", "root", "owner", "public",
    "default", "guest", "azerlingo",
})
MINIMUM_IDENTITY_LENGTH = 4
USERS_PATH = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+([^\\/\s\"'<>`|)（）、，。]+)|(?<![\w.])/(?:Users|home)/([^/\s\"'<>`|)]+)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
SECRETS = {
    "形如 OpenAI 密钥": re.compile(r"sk-[A-Za-z0-9_-]*[A-Za-z0-9]{20,}"),
    "形如 GitHub 令牌": re.compile(r"gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,}"),
    "形如 AWS 密钥": re.compile(r"AKIA[0-9A-Z]{16}"),
    "形如 Google 密钥": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "形如 Slack 令牌": re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    "私钥": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "DPAPI 密文": re.compile("AQAAANCMnd8" + "BFdERjHoAwE"),
}
MACHINE_IDENTIFIERS = re.compile(r"\b(?:DESKTOP|LAPTOP)-[A-Z0-9]{7}\b|\bS-1-5-21-\d{6,}")
PRIVATE_LINKS = re.compile(r"claude\.ai/[A-Za-z]")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_CHUNKS = frozenset({b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"sRGB", b"gAMA", b"pHYs", b"cHRM", b"sBIT", b"bKGD"})
JPEG_METADATA_MARKERS = {0xE1: "APP1（EXIF 或 XMP）", 0xED: "APP13（IPTC）", 0xFE: "注释"}
JPEG_START_OF_SCAN = 0xDA
BINARY_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".ico", ".tga", ".ttf")
GIF_COMMENT = 0xFE
GIF_APPLICATION = 0xFF
GIF_ANIMATION_APPLICATIONS = frozenset({b"NETSCAPE2.0", b"ANIMEXTS1.0"})


def tracked_files() -> list[str]:
    try:
        completed = subprocess.run(
            ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise unittest.SkipTest(f"git ls-files is not available: {error}") from error
    names = [name for name in completed.stdout.decode("utf-8").split("\0") if name]
    if not names:
        raise unittest.SkipTest("git tracks no files here")
    return names


def git_identity(key: str) -> str:
    completed = subprocess.run(["git", "config", key], cwd=ROOT, check=False, capture_output=True)
    return completed.stdout.decode("utf-8", "replace").strip()


def is_binary(name: str) -> bool:
    return name.lower().endswith(BINARY_SUFFIXES)


def text_of(name: str) -> str | None:
    if is_binary(name):
        return None
    return (ROOT / name).read_bytes().decode("utf-8", "replace")


def is_third_party(name: str) -> bool:
    return any(name == prefix or (prefix.endswith("/") and name.startswith(prefix)) for prefix in THIRD_PARTY_TEXT)


def local_identities() -> dict[str, str]:
    email = git_identity("user.email")
    candidates = {
        "本机的 Windows 用户名": os.environ.get("USERNAME", ""),
        "本机用户目录的名字": Path.home().name,
        "git 的 user.name": git_identity("user.name"),
        "git 的 user.email": email,
        "git 邮箱 @ 前面的部分": email.partition("@")[0],
    }
    return {
        label: value
        for label, value in candidates.items()
        if len(value) >= MINIMUM_IDENTITY_LENGTH and value.lower() not in GENERIC_ACCOUNT_NAMES
    }


def png_chunk_types(data: bytes) -> list[bytes]:
    types = []
    position = len(PNG_SIGNATURE)
    while position + 8 <= len(data):
        (length,) = struct.unpack(">I", data[position : position + 4])
        types.append(data[position + 4 : position + 8])
        position += 12 + length
    return types


def jpeg_markers(data: bytes) -> list[int]:
    markers = []
    position = 2
    while position + 4 <= len(data) and data[position] == 0xFF:
        marker = data[position + 1]
        markers.append(marker)
        if marker == JPEG_START_OF_SCAN:
            break
        (length,) = struct.unpack(">H", data[position + 2 : position + 4])
        position += 2 + length
    return markers


def gif_extensions(data: bytes) -> list[tuple[int, bytes]]:
    flags = data[10]
    position = 13 + (3 * (2 << (flags & 7)) if flags & 0x80 else 0)
    extensions = []
    while position < len(data):
        block = data[position]
        if block == 0x3B:
            break
        if block == 0x21:
            label = data[position + 1]
            position += 2
            first = data[position + 1 : position + 1 + data[position]]
            extensions.append((label, first))
        elif block == 0x2C:
            local_flags = data[position + 9]
            position += 10 + (3 * (2 << (local_flags & 7)) if local_flags & 0x80 else 0) + 1
        else:
            raise ValueError(f"unexpected GIF block {block:#x} at {position}")
        while data[position]:
            position += 1 + data[position]
        position += 1
    return extensions


class TrackedTextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names = tracked_files()
        cls.texts = {name: text for name in cls.names if (text := text_of(name)) is not None}

    def test_most_tracked_files_were_read(self):
        self.assertGreater(len(self.texts), 150)
        for name in ("README.md", "src/azerlingo/__init__.py", "docs/user-guide.md"):
            self.assertIn(name, self.texts)

    def test_no_real_user_folder_in_paths(self):
        for name, text in self.texts.items():
            for match in USERS_PATH.finditer(text):
                folder = match.group(1) or match.group(2)
                with self.subTest(file=name, folder=folder):
                    self.assertIn(folder, PLACEHOLDER_USERS)

    def test_no_e_mail_addresses(self):
        for name, text in self.texts.items():
            if is_third_party(name):
                continue
            for address in EMAIL.findall(text):
                if PLACEHOLDER_EMAILS.search(address):
                    continue
                with self.subTest(file=name, address=address):
                    self.assertIn(address, ALLOWED_EMAILS)

    def test_nothing_that_looks_like_a_secret(self):
        for name, text in self.texts.items():
            for reason, expression in SECRETS.items():
                for found in expression.findall(text):
                    with self.subTest(file=name, reason=reason):
                        self.assertIn(found, ALLOWED_KEY_LOOKALIKES, f"{name}: {reason}")

    def test_no_computer_names_or_account_identifiers(self):
        for name, text in self.texts.items():
            with self.subTest(file=name):
                self.assertIsNone(MACHINE_IDENTIFIERS.search(text))

    def test_no_private_design_links(self):
        for name, text in self.texts.items():
            with self.subTest(file=name):
                self.assertIsNone(PRIVATE_LINKS.search(text))


class LocalIdentityTests(unittest.TestCase):
    def test_tracked_files_do_not_contain_the_identity_of_this_computer(self):
        identities = local_identities()
        if not identities:
            self.skipTest("this computer has no distinctive user name or git identity")
        expressions = {
            label: re.compile(
                b"|".join(re.escape(value.encode(encoding)) for encoding in ("utf-8", "utf-16-le")), re.IGNORECASE
            )
            for label, value in identities.items()
        }
        for name in tracked_files():
            data = (ROOT / name).read_bytes()
            for label, expression in expressions.items():
                with self.subTest(file=name, identity=label):
                    self.assertIsNone(expression.search(data), f"{name} 含有{label}")


class TrackedImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names = tracked_files()

    def images(self, *suffixes):
        return [name for name in self.names if name.lower().endswith(suffixes)]

    def test_png_files_carry_no_text_or_exif_chunks(self):
        for name in self.images(".png"):
            data = (ROOT / name).read_bytes()
            with self.subTest(file=name):
                self.assertTrue(data.startswith(PNG_SIGNATURE))
                self.assertEqual(set(png_chunk_types(data)) - PNG_CHUNKS, set())

    def test_jpeg_files_carry_no_exif_or_comments(self):
        for name in self.images(".jpg", ".jpeg"):
            markers = jpeg_markers((ROOT / name).read_bytes())
            with self.subTest(file=name):
                self.assertIn(JPEG_START_OF_SCAN, markers)
                self.assertEqual([JPEG_METADATA_MARKERS[m] for m in markers if m in JPEG_METADATA_MARKERS], [])

    def test_gif_files_carry_no_comments(self):
        for name in self.images(".gif"):
            extensions = gif_extensions((ROOT / name).read_bytes())
            with self.subTest(file=name):
                self.assertEqual([label for label, _ in extensions if label == GIF_COMMENT], [])
                applications = {first for label, first in extensions if label == GIF_APPLICATION}
                self.assertLessEqual(applications, GIF_ANIMATION_APPLICATIONS)

    def test_files_read_as_text_are_text(self):
        for name in self.names:
            if not is_binary(name):
                with self.subTest(file=name):
                    self.assertNotIn(b"\0", (ROOT / name).read_bytes())


class ParserTests(unittest.TestCase):
    def test_png_parser_lists_text_chunks(self):
        def chunk(kind, body):
            return struct.pack(">I", len(body)) + kind + body + b"\0\0\0\0"

        data = PNG_SIGNATURE + chunk(b"IHDR", b"\0" * 13) + chunk(b"tEXt", b"Author\0x") + chunk(b"IEND", b"")
        self.assertEqual(png_chunk_types(data), [b"IHDR", b"tEXt", b"IEND"])

    def test_jpeg_parser_lists_exif_and_comment_segments(self):
        def segment(marker, body):
            return bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body

        data = b"\xff\xd8" + segment(0xE0, b"JFIF\0") + segment(0xE1, b"Exif\0\0") + segment(0xFE, b"hi") + segment(0xDA, b"")
        self.assertEqual(jpeg_markers(data), [0xE0, 0xE1, 0xFE, 0xDA])

    def test_gif_parser_lists_comment_and_application_extensions(self):
        header = b"GIF89a" + struct.pack("<HH", 1, 1) + bytes([0x80, 0, 0]) + b"\0\0\0\xff\xff\xff"
        application = b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
        comment = b"\x21\xfe\x05hello\x00"
        image = b"\x2c" + struct.pack("<HHHH", 0, 0, 1, 1) + b"\x00" + b"\x02\x02\x44\x01\x00"
        data = header + application + comment + image + b"\x3b"
        self.assertEqual(gif_extensions(data), [(GIF_APPLICATION, b"NETSCAPE2.0"), (GIF_COMMENT, b"hello")])

    def test_local_identities_skip_short_and_generic_names(self):
        for label, value in local_identities().items():
            with self.subTest(identity=label):
                self.assertGreaterEqual(len(value), MINIMUM_IDENTITY_LENGTH)
                self.assertNotIn(value.lower(), GENERIC_ACCOUNT_NAMES)


if __name__ == "__main__":
    unittest.main()
