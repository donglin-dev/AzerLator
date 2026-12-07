import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github/workflows"
WORKFLOW_PATH = WORKFLOWS / "release.yml"
CHECKS_PATH = WORKFLOWS / "checks.yml"
PINNED_ACTION = r"^actions/[\w-]+@[0-9a-f]{40}$"
VERSION_MARK = r"^\s*(- )?uses: \S+ # v\d+\.\d+\.\d+$"


def workflow_text():
    return WORKFLOW_PATH.read_text(encoding="utf-8")


def top_level_blocks(text):
    blocks = {}
    current = None
    for line in text.splitlines():
        match = re.match(r"^([\w-]+):", line)
        if match:
            current = match.group(1)
            blocks[current] = [line]
        elif current is not None:
            blocks[current].append(line)
    return {name: "\n".join(lines) for name, lines in blocks.items()}


def jobs(text):
    result = {}
    current = None
    for line in top_level_blocks(text)["jobs"].splitlines()[1:]:
        match = re.match(r"^  ([\w-]+):\s*$", line)
        if match:
            current = match.group(1)
            result[current] = []
        elif current is not None:
            result[current].append(line)
    return {name: "\n".join(lines) for name, lines in result.items()}


def steps(job):
    return [step for step in re.split(r"\n(?=      - )", job) if step.lstrip().startswith("- ")]


class EveryWorkflowTests(unittest.TestCase):
    def workflows(self):
        paths = sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml"))
        self.assertGreaterEqual(len(paths), 2)
        return {path.name: path.read_text(encoding="utf-8") for path in paths}

    def test_every_action_is_pinned_to_a_commit_with_its_version(self):
        for name, text in self.workflows().items():
            lines = [line for line in text.splitlines() if re.search(r"\buses:", line)]
            self.assertGreater(len(lines), 0, name)
            for line in lines:
                with self.subTest(workflow=name, line=line):
                    self.assertRegex(re.search(r"uses: (\S+)", line).group(1), PINNED_ACTION)
                    self.assertRegex(line, VERSION_MARK)

    def test_comments_only_mark_action_versions(self):
        for name, text in self.workflows().items():
            for line in text.splitlines():
                if "#" not in line:
                    continue
                with self.subTest(workflow=name, line=line):
                    self.assertRegex(line, VERSION_MARK)

    def test_top_level_permissions_are_read_only(self):
        for name, text in self.workflows().items():
            with self.subTest(workflow=name):
                permissions = top_level_blocks(text)["permissions"]
                self.assertEqual(permissions.strip().split("\n"), ["permissions:", "  contents: read"])

    def test_every_checkout_drops_its_credentials(self):
        for name, text in self.workflows().items():
            for job_name, job in jobs(text).items():
                for step in steps(job):
                    if "actions/checkout@" not in step:
                        continue
                    with self.subTest(workflow=name, job=job_name):
                        self.assertIn("persist-credentials: false", step)

    def test_no_workflow_runs_with_the_permissions_of_the_target_branch(self):
        for name, text in self.workflows().items():
            with self.subTest(workflow=name):
                self.assertNotIn("pull_request_target", text)
                self.assertNotIn("workflow_run", text)

    def test_python_version_comes_from_the_packaging_file(self):
        for name, text in self.workflows().items():
            with self.subTest(workflow=name):
                self.assertNotRegex(text, r"python-version:")
                self.assertEqual(
                    text.count("actions/setup-python@"),
                    text.count("python-version-file: packaging/python-version.txt"),
                )


class ChecksWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = CHECKS_PATH.read_text(encoding="utf-8")
        self.jobs = jobs(self.text)

    def test_runs_on_pushes_and_pull_requests(self):
        self.assertIn("on: [push, pull_request]", self.text)

    def test_only_reads_the_repository(self):
        self.assertNotIn("write", self.text)
        self.assertNotIn("secrets.", self.text)

    def test_steps_in_order(self):
        check = self.jobs["check"]
        positions = [
            check.index(item)
            for item in (
                "actions/checkout@",
                "python-version-file: packaging/python-version.txt",
                "python -m pip install -e '.[dev]'",
                "python -m pip install --require-hashes -r packaging/requirements-build.txt",
                "python -m unittest discover -s tests",
                "python -m ruff check .",
                "python -m build",
            )
        ]
        self.assertEqual(positions, sorted(positions))

    def test_packaging_tools_are_installed_so_no_test_module_is_skipped(self):
        self.assertIn("pyinstaller==", (ROOT / "packaging/requirements-build.txt").read_text(encoding="utf-8"))
        self.assertIn("requirements-build.txt", self.jobs["check"])


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = workflow_text()
        self.jobs = jobs(self.text)

    def test_triggers_are_manual_and_version_tags(self):
        on = top_level_blocks(self.text)["on"]
        self.assertIn("workflow_dispatch:", on)
        self.assertRegex(on, r"tags:\s*\n\s*- 'v\*'")
        self.assertNotIn("pull_request_target", self.text)

    def test_top_level_permissions_are_read_only(self):
        permissions = top_level_blocks(self.text)["permissions"]
        self.assertEqual(permissions.strip().split("\n"),["permissions:", "  contents: read"])

    def test_only_the_release_job_can_write_contents(self):
        self.assertEqual(self.text.count("contents: write"), 1)
        self.assertIn("contents: write", self.jobs["release"])
        self.assertEqual(set(self.jobs), {"test", "build", "release", "curseforge", "wago"})

    def test_release_job_runs_only_for_tags_after_build(self):
        release = self.jobs["release"]
        self.assertIn("needs: build", release)
        self.assertIn("if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')", release)
        self.assertIn('gh release create "$env:GITHUB_REF_NAME"', release)
        self.assertIn("GH_TOKEN: ${{ github.token }}", release)
        self.assertIn("SHA256SUMS.txt", release)
        self.assertNotIn("installed-files.sha256", release)

    def test_addon_site_jobs_run_after_the_release_with_only_their_own_token(self):
        for job, token in (("curseforge", "CURSEFORGE_API_TOKEN"), ("wago", "WAGO_API_TOKEN")):
            with self.subTest(job=job):
                text = self.jobs[job]
                self.assertIn("needs: release", text)
                self.assertIn("if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')", text)
                self.assertNotIn("permissions:", text)
                self.assertNotIn("pip install", text)
                holders = [step for step in steps(text) if "secrets." in step]
                self.assertEqual(len(holders), 1)
                self.assertIn(f"python tools/publish_color_block.py --upload {job}", holders[0])
                self.assertEqual(re.findall(r"secrets\.(\w+)", text), [token])
        self.assertEqual(self.text.count("secrets"), 2)

    def test_color_block_zip_is_kept_before_the_curseforge_upload(self):
        self.assert_in_order(self.jobs["curseforge"], [
            "--pack dist-color-block", "actions/upload-artifact@", "if-no-files-found: error", "--upload curseforge",
        ])

    def test_tag_is_checked_against_the_program_version_before_anything_is_installed(self):
        test = self.jobs["test"]
        tag_step = next(step for step in steps(test) if "check_release_tag.py" in step)
        self.assertIn("if: github.ref_type == 'tag'", tag_step)
        self.assertIn('python tools/check_release_tag.py --tag "$env:GITHUB_REF_NAME"', tag_step)
        self.assertIn("shell: pwsh", tag_step)
        self.assertNotIn("${{", tag_step)
        self.assert_in_order(test, ["python-version-file:", "check_release_tag.py", "pip install"])
        self.assertIn("needs: test", self.jobs["build"])
        self.assertIn("needs: build", self.jobs["release"])

    def assert_in_order(self, job, expected):
        positions = [job.index(item) for item in expected]
        self.assertEqual(positions, sorted(positions))

    def test_test_job_steps_in_order(self):
        test = self.jobs["test"]
        self.assertIn("runs-on: windows-latest", test)
        self.assert_in_order(test, [
            "actions/checkout@",
            "python-version-file: packaging/python-version.txt",
            "python -m pip install -e '.[dev]'",
            "python -m pip install --require-hashes -r packaging/requirements-build.txt",
            "python -m unittest discover -s tests",
            "python -m ruff check .",
        ])
        self.assertNotIn("build_installer.py", test)
        self.assertNotIn("upload-artifact", test)

    def test_build_job_runs_after_test_on_a_fresh_runner(self):
        build = self.jobs["build"]
        self.assertIn("runs-on: windows-latest", build)
        self.assertIn("needs: test", build)
        self.assert_in_order(build, [
            "actions/checkout@",
            "python-version-file: packaging/python-version.txt",
            "packaging/inno-setup.json",
            "python tools/build_installer.py --output dist-installer",
            "actions/upload-artifact@",
        ])

    def test_build_job_installs_no_python_packages(self):
        build = self.jobs["build"]
        self.assertNotIn("pip install", build)
        self.assertIsNone(re.search(r"\bpip\b", build))
        self.assertNotIn("unittest", build)
        self.assertNotIn("ruff", build)

    def test_checkout_does_not_keep_credentials(self):
        for name in ("test", "build"):
            with self.subTest(job=name):
                self.assertIn("persist-credentials: false", self.jobs[name])

    def test_inno_setup_installer_is_verified_before_running(self):
        build = self.jobs["build"]
        for text in ("Get-FileHash", "Get-AuthenticodeSignature", "throw", "/CURRENTUSER", "/VERYSILENT"):
            with self.subTest(text=text):
                self.assertIn(text, build)
        self.assertLess(build.index("Get-AuthenticodeSignature"), build.index("/VERYSILENT"))
        self.assertLess(build.index("Get-FileHash"), build.index("/VERYSILENT"))

    def test_uploaded_artifacts(self):
        build = self.jobs["build"]
        for name in ("SHA256SUMS.txt", "installed-files.sha256", "-setup.exe"):
            with self.subTest(name=name):
                self.assertIn(name, build)


if __name__ == "__main__":
    unittest.main()
