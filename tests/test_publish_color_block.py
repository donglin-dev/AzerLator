import http.client
import http.server
import importlib.util
import io
import json
import os
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from email.parser import BytesParser
from email.policy import HTTP
from pathlib import Path
from unittest.mock import patch

import azerlator

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "token-example"
TOC = (
    "## Interface: 16001\n## Title: AzerLator\n## Version: 0.8.0\n"
    "## X-Curse-Project-ID: 123456\n## X-Wago-ID: abCD1234\nAzerLator.lua\nLanguage.lua\n"
)
CHANGELOG = "# Color block changelog\n\n## 0.8.0\n\n- New.\n\n## 0.7.0\n\n- Old.\n"
CURSEFORGE_VERSIONS = "https://wow.curseforge.com/api/game/wow/versions"
CURSEFORGE_UPLOAD = "https://wow.curseforge.com/api/projects/123456/upload-file"
WAGO_VERSIONS = "https://addons.wago.io/api/data/game"
WAGO_UPLOAD = "https://addons.wago.io/api/projects/abCD1234/version"
ENVIRONMENTS = {"curseforge": {"CURSEFORGE_API_TOKEN": TOKEN}, "wago": {"WAGO_API_TOKEN": TOKEN}}
UPLOADS = {"curseforge": CURSEFORGE_UPLOAD, "wago": WAGO_UPLOAD}
VERSION_LISTS = {"curseforge": CURSEFORGE_VERSIONS, "wago": WAGO_VERSIONS}


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"tools/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


publish = load_tool("publish_color_block")
build = load_tool("build_installer")


def json_answer(status, value):
    return publish.Answer(status, json.dumps(value).encode())


class FakeSite:
    def __init__(self):
        self.requests = []
        self.answers = {
            CURSEFORGE_VERSIONS: json_answer(200, [
                {"id": 11, "gameVersionTypeID": 517, "name": "1.60.1"},
                {"id": 22, "gameVersionTypeID": 88568, "name": "1.60.0"},
                {"id": 33, "gameVersionTypeID": 88568, "name": "1.60.1"},
            ]),
            CURSEFORGE_UPLOAD: json_answer(200, {"id": 987}),
            WAGO_VERSIONS: json_answer(200, {"patches": {"retail": ["12.1.5"], "forever": ["1.60.0", "1.60.1"]}}),
            WAGO_UPLOAD: json_answer(201, {}),
        }

    def send(self, request):
        self.requests.append(request)
        answer = self.answers[request.full_url]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def posts(self):
        return [request for request in self.requests if request.get_method() == "POST"]


def form_parts(request):
    header = f"Content-Type: {request.get_header('Content-type')}\r\n\r\n".encode()
    message = BytesParser(policy=HTTP).parsebytes(header + request.data)
    return {part.get_param("name", header="content-disposition"): part for part in message.iter_parts()}


class TocAndNotesTests(unittest.TestCase):
    def test_toc_field_reads_one_line(self):
        self.assertEqual(publish.toc_field(TOC, "X-Wago-ID"), "abCD1234")
        self.assertEqual(publish.toc_field("## Version: 0.8.0 \r\n## X: y\r\n", "Version"), "0.8.0")
        self.assertIsNone(publish.toc_field(TOC, "X-License"))
        self.assertIsNone(publish.toc_field("## X-Wago-ID:\n## Version: 0.8.0\n", "X-Wago-ID"))

    def test_interface_number_becomes_a_game_version(self):
        self.assertEqual(publish.game_version("16001"), "1.60.1")
        self.assertEqual(publish.game_version("120105"), "12.1.5")
        for interface in ("", "1600", "16001, 11509", "x"):
            with self.subTest(interface=interface), self.assertRaises(publish.PublishError):
                publish.game_version(interface)

    def test_release_notes_are_the_section_of_one_version(self):
        self.assertEqual(publish.release_notes(CHANGELOG, "0.8.0"), "- New.")
        self.assertEqual(publish.release_notes(CHANGELOG, "0.7.0"), "- Old.")
        for text, version in ((CHANGELOG, "0.8"), ("## 0.8.0\n\n## 0.7.0\n\n- Old.\n", "0.8.0")):
            with self.subTest(version=version), self.assertRaises(publish.PublishError):
                publish.release_notes(text, version)

    def test_this_version_has_release_notes(self):
        changelog = (ROOT / "docs/color-block-changelog.md").read_text(encoding="utf-8")
        self.assertTrue(publish.release_notes(changelog, azerlator.__version__))


class ZipTests(unittest.TestCase):
    def test_zip_holds_exactly_the_color_block_files(self):
        with zipfile.ZipFile(io.BytesIO(publish.color_block_zip(ROOT))) as archive:
            self.assertEqual(sorted(archive.namelist()), sorted(f"AzerLator/{name}" for name in build.ADDON_FILES))
            for name in build.ADDON_FILES:
                self.assertEqual(archive.read(f"AzerLator/{name}"), (ROOT / "addon/AzerLator" / name).read_bytes())


class RepositoryTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repository = Path(folder.name)
        self.addon = self.repository / "addon/AzerLator"
        self.addon.mkdir(parents=True)
        (self.repository / "docs").mkdir()
        (self.repository / "docs/color-block-changelog.md").write_text(CHANGELOG, encoding="utf-8")
        (self.addon / "AzerLator.toc").write_bytes(TOC.encode())
        (self.addon / "AzerLator.lua").write_bytes(b"print(1)\n")
        (self.addon / "Language.lua").write_bytes(b"print(2)\r\n")
        (self.addon / "AzerLator.tga").write_bytes(bytes(range(256)))
        (self.addon / "notes.txt").write_bytes(b"not published")
        self.site = FakeSite()

    def publish(self, site, environment=None):
        return publish.publish(
            site, self.repository, ENVIRONMENTS[site] if environment is None else environment, self.site.send,
        )

    def failure(self, site, environment=None):
        with self.assertRaises(publish.PublishError) as caught:
            self.publish(site, environment)
        return str(caught.exception)

    def run_main(self, arguments, environment):
        output = io.StringIO()
        with (
            patch.object(publish, "REPOSITORY", self.repository),
            patch.object(publish, "send", self.site.send),
            patch.dict(os.environ, environment),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            code = publish.main(arguments)
        return code, output.getvalue()


class UploadTests(RepositoryTestCase):
    def assert_common_headers(self):
        for request in self.site.requests:
            self.assertEqual(request.get_header("User-agent"), "AzerLator-release")
            self.assertEqual(request.get_header("Accept"), "application/json")

    def assert_form(self, request, metadata):
        parts = form_parts(request)
        self.assertEqual(sorted(parts), ["file", "metadata"])
        self.assertEqual(json.loads(parts["metadata"].get_payload(decode=True)), metadata)
        self.assertIsNone(parts["metadata"].get_filename())
        self.assertEqual(parts["file"].get_filename(), "AzerLator-0.8.0.zip")
        with zipfile.ZipFile(io.BytesIO(parts["file"].get_payload(decode=True))) as archive:
            self.assertEqual(archive.read("AzerLator/AzerLator.tga"), bytes(range(256)))
            self.assertEqual(archive.read("AzerLator/Language.lua"), b"print(2)\r\n")
        self.assertIn(publish.color_block_zip(self.repository), request.data)

    def test_curseforge_upload(self):
        self.assertIn("0.8.0", self.publish("curseforge"))
        self.assertEqual(
            [(request.get_method(), request.full_url) for request in self.site.requests],
            [("GET", CURSEFORGE_VERSIONS), ("POST", CURSEFORGE_UPLOAD)],
        )
        self.assert_common_headers()
        for request in self.site.requests:
            self.assertEqual(request.get_header("X-api-token"), TOKEN)
            self.assertIsNone(request.get_header("Authorization"))
        self.assert_form(self.site.requests[1], {
            "displayName": "0.8.0", "gameVersions": [33], "releaseType": "release",
            "changelog": "- New.", "changelogType": "markdown",
        })

    def test_wago_upload(self):
        self.assertIn("0.8.0", self.publish("wago"))
        self.assertEqual(
            [(request.get_method(), request.full_url) for request in self.site.requests],
            [("GET", WAGO_VERSIONS), ("POST", WAGO_UPLOAD)],
        )
        self.assert_common_headers()
        self.assertNotIn(TOKEN, str(self.site.requests[0].header_items()))
        self.assertEqual(self.site.requests[1].get_header("Authorization"), f"Bearer {TOKEN}")
        self.assertIsNone(self.site.requests[1].get_header("X-api-token"))
        self.assert_form(self.site.requests[1], {
            "label": "0.8.0", "stability": "stable", "supported_forever_patches": ["1.60.1"], "changelog": "- New.",
        })


class NotReadyTests(RepositoryTestCase):
    def test_missing_project_id_skips_the_site(self):
        (self.addon / "AzerLator.toc").write_text("## Interface: 16001\n## Version: 0.8.0\n", encoding="utf-8")
        for site in UPLOADS:
            with self.subTest(site=site):
                self.assertIn("跳过", self.publish(site, {}))
                code, output = self.run_main(["--upload", site], {})
                self.assertEqual(code, 0)
                self.assertIn("跳过", output)
        self.assertEqual(self.site.requests, [])

    def test_missing_token_is_an_error(self):
        for site, environment in ENVIRONMENTS.items():
            name = next(iter(environment))
            for values in ({}, {name: ""}, {name: " \n"}):
                with self.subTest(site=site, values=values):
                    self.assertIn(name, self.failure(site, values))
        self.assertEqual(self.site.requests, [])

    def test_line_break_after_the_token_is_dropped(self):
        self.publish("curseforge", {"CURSEFORGE_API_TOKEN": f"{TOKEN}\r\n"})
        self.assertEqual(self.site.requests[1].get_header("X-api-token"), TOKEN)

    def test_token_that_cannot_be_a_header_is_an_error_without_showing_it(self):
        for token in (f"{TOKEN}\nsecond", f"{TOKEN} second", f"{TOKEN}é"):
            with self.subTest(token=token):
                self.assertNotIn(TOKEN, self.failure("wago", {"WAGO_API_TOKEN": token}))
        self.assertEqual(self.site.requests, [])

    def test_missing_release_notes_stop_before_any_request(self):
        (self.repository / "docs/color-block-changelog.md").write_text("## 0.7.0\n\n- Old.\n", encoding="utf-8")
        self.assertIn("0.8.0", self.failure("wago"))
        self.assertEqual(self.site.requests, [])


class FailureTests(RepositoryTestCase):
    def test_unknown_game_version_stops_before_upload(self):
        lists = {
            "curseforge": ([], [{"id": 11, "gameVersionTypeID": 517, "name": "1.60.1"}]),
            "wago": ({"patches": {"forever": ["1.60.0"]}}, {"patches": {"forever": [], "retail": ["1.60.1"]}}),
        }
        for site, values in lists.items():
            for value in values:
                with self.subTest(site=site, value=value):
                    self.site.answers[VERSION_LISTS[site]] = json_answer(200, value)
                    self.assertIn("1.60.1", self.failure(site))
        self.assertEqual(self.site.posts(), [])

    def test_unreadable_version_list_stops_before_upload(self):
        answers = (
            publish.Answer(302, b""), publish.Answer(401, b"{}"), publish.Answer(200, b"<html>1.60.1</html>"),
            publish.Answer(200, b"\xff"), json_answer(200, "1.60.1"), json_answer(200, ["1.60.1"]),
            json_answer(200, {"patches": ["1.60.1"]}), json_answer(200, {"patches": {"forever": "1.60.1"}}),
            json_answer(200, [{"gameVersionTypeID": 88568, "name": "1.60.1"}]), TimeoutError("timed out"),
        )
        for site, address in VERSION_LISTS.items():
            for answer in answers:
                with self.subTest(site=site, answer=answer):
                    self.site.answers[address] = answer
                    self.failure(site)
        self.assertEqual(self.site.posts(), [])

    def test_unexpected_answers_are_failures(self):
        for site, address in UPLOADS.items():
            for status in (302, 403, 404, 500):
                with self.subTest(site=site, status=status):
                    self.site.answers[address] = publish.Answer(status, b"<html>login</html>")
                    self.assertIn(str(status), self.failure(site))
        self.site.answers[WAGO_UPLOAD] = publish.Answer(200, b"<html>maintenance</html>")
        self.assertIn("200", self.failure("wago"))
        for body in (b"<html>maintenance</html>", b"{}", b"[]", b'{"id": "1"}', b'{"id": true}', b"\xff"):
            with self.subTest(body=body):
                self.site.answers[CURSEFORGE_UPLOAD] = publish.Answer(200, body)
                self.assertIn("200", self.failure("curseforge"))

    def test_failed_upload_is_sent_once(self):
        outcomes = (
            TimeoutError("timed out"), urllib.error.URLError("refused"), http.client.IncompleteRead(b""),
            ValueError("bad answer"),
            publish.Answer(500, b""),
        )
        for site, address in UPLOADS.items():
            for outcome in outcomes:
                with self.subTest(site=site, outcome=outcome):
                    self.site.requests.clear()
                    self.site.answers[address] = outcome
                    self.assertIn("先到网站上看", self.failure(site))
                    self.assertEqual(len(self.site.posts()), 1)

    def test_token_never_reaches_the_output(self):
        outcomes = (
            publish.Answer(500, f"bad token {TOKEN}".encode()),
            publish.Answer(500, b"x" * 1995 + TOKEN.encode()),
            urllib.error.URLError(f"bad header {TOKEN}"),
        )
        for site, upload_address in UPLOADS.items():
            for address in (VERSION_LISTS[site], upload_address):
                for outcome in outcomes:
                    with self.subTest(site=site, address=address, outcome=outcome):
                        self.site = FakeSite()
                        self.site.answers[address] = outcome
                        code, output = self.run_main(["--upload", site], ENVIRONMENTS[site])
                        self.assertEqual(code, 1)
                        self.assertNotIn("token", output.replace("bad token", ""))

    def test_escaped_token_never_reaches_the_output(self):
        token = "12|ab/cd+ef"
        for escaped in (
            r"12|ab\/cd+ef", r"12|ab\\/cd+ef", "12%7Cab%2Fcd%2Bef", "12%7cab/cd%2bef", r"12\u007Cab\u002fcd\u002Bef",
        ):
            with self.subTest(escaped=escaped):
                self.site.answers[WAGO_UPLOAD] = publish.Answer(500, f"bad <{escaped}>".encode())
                code, output = self.run_main(["--upload", "wago"], {"WAGO_API_TOKEN": token})
                self.assertEqual(code, 1)
                self.assertIn("bad <***>", output)

    def test_answer_of_a_successful_upload_is_not_shown(self):
        for site, (status, address) in {"curseforge": (200, CURSEFORGE_UPLOAD), "wago": (201, WAGO_UPLOAD)}.items():
            with self.subTest(site=site):
                self.site.answers[address] = json_answer(status, {"id": 987, "note": "##[error]x"})
                code, output = self.run_main(["--upload", site], ENVIRONMENTS[site])
                self.assertEqual(code, 0)
                self.assertNotIn("note", output)

    def test_deeply_nested_answer_is_a_failure(self):
        self.site.answers[CURSEFORGE_UPLOAD] = publish.Answer(200, b"[" * 200000)
        self.assertIn("先到网站上看", self.failure("curseforge"))

    def test_failure_shows_a_limited_answer_on_one_line(self):
        self.site.answers[WAGO_UPLOAD] = publish.Answer(422, b"wrong label\n::error::x\r\n##[error]z " + b"y" * 5000)
        code, output = self.run_main(["--upload", "wago"], ENVIRONMENTS["wago"])
        self.assertEqual(code, 1)
        self.assertIn("wrong label ::error::x", output)
        self.assertNotIn("##[", output)
        self.assertEqual(len(output.splitlines()), 1)
        self.assertLess(output.count("y"), 2001)


class LoginHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.answer_with_login()

    def do_GET(self):
        self.answer_with_login()

    def answer_with_login(self):
        self.server.paths.append(self.path)
        if self.path == "/login":
            self.send_response(200)
        else:
            self.send_response(302)
            self.send_header("Location", "https://[" if self.path == "/malformed" else "/login")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format, *args):
        return


class SendTests(unittest.TestCase):
    def test_redirects_are_failures_and_are_not_followed(self):
        with http.server.HTTPServer(("127.0.0.1", 0), LoginHandler) as server:
            server.paths = []
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                address = f"http://127.0.0.1:{server.server_port}/upload"
                with patch.dict(os.environ, {"no_proxy": "127.0.0.1"}):
                    for data in (b"x", None):
                        with self.subTest(data=data):
                            self.assertEqual(publish.send(urllib.request.Request(address, data=data)).status, 302)
                    malformed = publish.send(urllib.request.Request(address.replace("/upload", "/malformed")))
                    login = publish.send(urllib.request.Request(address.replace("/upload", "/login")))
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(malformed.status, 302)
        self.assertEqual(login, publish.Answer(200, b""))
        self.assertEqual(server.paths, ["/upload", "/upload", "/malformed", "/login"])

    def test_silent_site_times_out_after_one_connection(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            request = urllib.request.Request(f"http://127.0.0.1:{listener.getsockname()[1]}/upload", data=b"x")
            with (
                patch.dict(os.environ, {"no_proxy": "127.0.0.1"}),
                patch.object(publish, "TIMEOUT_SECONDS", 0.2),
                self.assertRaises(TimeoutError),
            ):
                publish.send(request)
            listener.settimeout(0.2)
            listener.accept()[0].close()
            with self.assertRaises(TimeoutError):
                listener.accept()


class CommandTests(RepositoryTestCase):
    def test_pack_writes_the_zip(self):
        folder = self.repository / "out/packed"
        code, output = self.run_main(["--pack", str(folder)], {})
        self.assertEqual(code, 0)
        self.assertIn("AzerLator-0.8.0.zip", output)
        self.assertEqual([path.name for path in folder.iterdir()], ["AzerLator-0.8.0.zip"])
        self.assertEqual((folder / "AzerLator-0.8.0.zip").read_bytes(), publish.color_block_zip(self.repository))
        self.assertEqual(self.site.requests, [])

    def test_upload_reports_success(self):
        for site, environment in ENVIRONMENTS.items():
            with self.subTest(site=site):
                code, output = self.run_main(["--upload", site], environment)
                self.assertEqual(code, 0)
                self.assertIn("0.8.0", output)

    def test_exactly_one_action_is_required(self):
        for arguments in ([], ["--pack", "out", "--upload", "wago"], ["--upload", "github"]):
            with (
                self.subTest(arguments=arguments),
                self.assertRaises(SystemExit) as caught,
            ):
                self.run_main(arguments, {})
            self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
