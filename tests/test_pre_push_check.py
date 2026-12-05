import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZERO = "0" * 40
PUBLIC_NAME = "Public Maintainer"
PUBLIC_EMAIL = "12345+maintainer@users.noreply.github.com"
PRIVATE_NAME = "Private_Person"
PRIVATE_EMAIL = "private.person+home@mail.example"


def load_pre_push_check():
    spec = importlib.util.spec_from_file_location("pre_push_check", ROOT / "tools/pre_push_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hook = load_pre_push_check()


def git_environment(name=PUBLIC_NAME, email=PUBLIC_EMAIL):
    return {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": name,
        "GIT_AUTHOR_EMAIL": email,
        "GIT_COMMITTER_NAME": name,
        "GIT_COMMITTER_EMAIL": email,
    }


def git(repository, *arguments, name=PUBLIC_NAME, email=PUBLIC_EMAIL):
    completed = subprocess.run(
        ["git", *arguments], cwd=repository, env=git_environment(name, email), check=True, capture_output=True
    )
    return completed.stdout.decode("utf-8").strip()


def commit(repository, file_name, content, message, **identity):
    path = repository / file_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    git(repository, "add", "-A", **identity)
    git(repository, "commit", "-m", message, **identity)
    return git(repository, "rev-parse", "HEAD")


def terms(*values):
    return [hook.Term(f"第 {index} 项", value) for index, value in enumerate(values, 1)]


class UpdateTests(unittest.TestCase):
    def test_parses_the_lines_git_writes_to_the_hook(self):
        text = f"refs/heads/main {'a' * 40} refs/heads/main {'b' * 40}\n(delete) {ZERO} refs/heads/old {'c' * 40}\n\n"
        self.assertEqual(
            hook.parse_updates(text),
            [
                hook.Update("refs/heads/main", "a" * 40, "refs/heads/main", "b" * 40),
                hook.Update("(delete)", ZERO, "refs/heads/old", "c" * 40),
            ],
        )

    def test_malformed_line_is_an_error(self):
        with self.assertRaises(hook.HookError):
            hook.parse_updates("refs/heads/main only-two-fields\n")

    def test_main_and_version_tags_may_be_pushed(self):
        for remote_ref in ("refs/heads/main", "refs/tags/v1.0.0", "refs/tags/v0.4.12"):
            with self.subTest(ref=remote_ref):
                self.assertIsNone(hook.ref_problem(hook.Update("refs/heads/main", "a" * 40, remote_ref, ZERO)))

    def test_other_branches_and_tags_are_refused(self):
        for remote_ref in (
            "refs/heads/claude/feature", "refs/heads/dev", "refs/heads/main2", "refs/tags/1.0.0",
            "refs/tags/v1.0", "refs/tags/v1.0.0-rc1", "refs/notes/commits",
        ):
            with self.subTest(ref=remote_ref):
                problem = hook.ref_problem(hook.Update("refs/heads/x", "a" * 40, remote_ref, ZERO))
                self.assertIn(remote_ref, problem)

    def test_deleting_a_remote_ref_is_allowed(self):
        self.assertIsNone(hook.ref_problem(hook.Update("(delete)", ZERO, "refs/heads/claude/old", "c" * 40)))


class TermTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name) / "Homefolder"
        self.home.mkdir()

    def test_default_file_is_in_the_home_folder_outside_the_repository(self):
        path = hook.terms_file({}, self.home)
        self.assertEqual(path, self.home / ".azerlator-private-terms.txt")
        self.assertFalse(path.is_relative_to(ROOT))

    def test_environment_variable_names_another_file(self):
        other = self.home / "elsewhere.txt"
        self.assertEqual(hook.terms_file({"AZERLATOR_PRIVATE_TERMS": str(other)}, self.home), other)

    def test_missing_file_refuses_the_push_and_says_how_to_create_it(self):
        with self.assertRaises(hook.HookError) as raised:
            hook.load_terms(self.home / "missing.txt", {"USERNAME": "Someuser"}, self.home.name)
        self.assertIn("missing.txt", str(raised.exception))
        self.assertIn("docs/development.md", str(raised.exception))
        self.assertTrue((ROOT / hook.SETUP_DOCUMENT).is_file())

    def test_reads_one_term_per_line_and_adds_the_account_names(self):
        path = self.home / "terms.txt"
        path.write_text(f"\ufeff{PRIVATE_NAME}\n\n  {PRIVATE_EMAIL}  \n", encoding="utf-8")
        loaded = hook.load_terms(path, {"USERNAME": "Someuser"}, self.home.name)
        self.assertEqual([term.value for term in loaded], [PRIVATE_NAME, PRIVATE_EMAIL, "Someuser", "Homefolder"])
        for term in loaded:
            self.assertNotIn(term.value, term.label)

    def test_empty_file_is_accepted_and_generic_or_short_names_are_skipped(self):
        path = self.home / "terms.txt"
        path.write_text("", encoding="utf-8")
        self.assertEqual(hook.load_terms(path, {"USERNAME": "runneradmin"}, "abc"), [])

    def test_terms_shorter_than_four_characters_in_the_file_are_an_error(self):
        path = self.home / "terms.txt"
        path.write_text("ab\n", encoding="utf-8")
        with self.assertRaises(hook.HookError):
            hook.load_terms(path, {}, "")

    def test_terms_outside_ascii_may_be_two_characters_long(self):
        path = self.home / "terms.txt"
        path.write_text("张三\n", encoding="utf-8")
        self.assertEqual([term.value for term in hook.load_terms(path, {}, "")], ["张三"])

    def test_a_single_character_outside_ascii_is_an_error(self):
        path = self.home / "terms.txt"
        path.write_text("张\n", encoding="utf-8")
        with self.assertRaises(hook.HookError):
            hook.load_terms(path, {}, "")


class CommitTests(unittest.TestCase):
    def commit(self, **changes):
        fields = {
            "sha": "a" * 40,
            "author_name": PUBLIC_NAME,
            "author_email": PUBLIC_EMAIL,
            "committer_name": PUBLIC_NAME,
            "committer_email": PUBLIC_EMAIL,
            "message": "Add feature\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n",
        }
        return hook.Commit(**{**fields, **changes})

    def problems(self, **changes):
        return hook.commit_problems(self.commit(**changes), terms(PRIVATE_NAME, PRIVATE_EMAIL))

    def test_clean_commit_has_no_problems(self):
        self.assertEqual(self.problems(), [])

    def test_commits_made_on_the_github_website_are_accepted(self):
        self.assertEqual(self.problems(committer_name="GitHub", committer_email="noreply@github.com"), [])
        self.assertEqual(
            self.problems(author_email="49699333+dependabot[bot]@users.noreply.github.com"), []
        )

    def test_personal_e_mail_is_refused_for_author_and_committer(self):
        for field in ("author_email", "committer_email"):
            for email in ("someone@personal.example", "x@users.noreply.github.com.evil.example", "", "noreply@github.com.example"):
                with self.subTest(field=field, email=email):
                    problems = self.problems(**{field: email})
                    self.assertEqual(len(problems), 1)
                    self.assertIn("noreply", problems[0])
                    self.assertIn("aaaaaaa", problems[0])

    def test_private_terms_are_found_in_names_and_message_without_case(self):
        for field, value in (
            ("author_name", PRIVATE_NAME.upper()),
            ("committer_name", f"x {PRIVATE_NAME.lower()} y"),
            ("message", f"Fix\n\nReported by {PRIVATE_EMAIL}\n"),
        ):
            with self.subTest(field=field):
                problems = self.problems(**{field: value})
                self.assertEqual(len(problems), 1)
                self.assertNotIn(PRIVATE_NAME.lower(), problems[0].lower())
                self.assertNotIn(PRIVATE_EMAIL, problems[0])

    def test_secrets_and_user_folders_in_the_message_are_refused(self):
        for message in (
            "use sk-proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2",
            "see C:" + "\\Users\\" + "Somebody\\notes.txt",
            "token ghp_" + "a" * 36,
        ):
            with self.subTest(message=message[:12]):
                self.assertEqual(len(self.problems(message=message)), 1)

    def test_parses_git_log_records(self):
        raw = hook.RECORD_SEPARATOR.join(
            hook.FIELD_SEPARATOR.join(parts)
            for parts in (
                ("a" * 40, "N1", "e1", "N2", "e2", "subject\n\nbody\n"),
                ("b" * 40, "N3", "e3", "N4", "e4", "second\n"),
            )
        ) + hook.RECORD_SEPARATOR + "\n"
        commits = hook.parse_commits(raw)
        self.assertEqual([c.sha for c in commits], ["a" * 40, "b" * 40])
        self.assertEqual(commits[0].message, "subject\n\nbody\n")
        self.assertEqual((commits[1].author_name, commits[1].committer_email), ("N3", "e4"))


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.remote = self.root / "remote.git"
        self.repository = self.root / "work"
        subprocess.run(["git", "init", "--bare", "-q", str(self.remote)], check=True, env=git_environment())
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repository)], check=True, env=git_environment())
        git(self.repository, "remote", "add", "origin", str(self.remote))
        self.first = commit(self.repository, "a.txt", "one\n", "first")
        git(self.repository, "push", "-q", "origin", "main")
        self.environment = git_environment()

    def update(self, local_sha, remote_sha, ref="refs/heads/main"):
        return hook.Update(ref, local_sha, ref, remote_sha)

    def test_only_commits_the_remote_does_not_have_are_listed(self):
        second = commit(self.repository, "b.txt", "two\n", "second")
        third = commit(self.repository, "c.txt", "three\n", "third")
        pushed = hook.pushed_commits(self.repository, [self.update(third, self.first)], "origin", self.environment)
        self.assertEqual(set(pushed), {second, third})

    def test_new_ref_lists_what_no_remote_branch_contains(self):
        second = commit(self.repository, "b.txt", "two\n", "second")
        pushed = hook.pushed_commits(
            self.repository, [self.update(second, ZERO, "refs/tags/v1.0.0")], "origin", self.environment
        )
        self.assertEqual(pushed, [second])

    def test_deletions_list_nothing(self):
        pushed = hook.pushed_commits(
            self.repository, [hook.Update("(delete)", ZERO, "refs/heads/old", self.first)], "origin", self.environment
        )
        self.assertEqual(pushed, [])

    def test_reads_identity_and_message_of_pushed_commits(self):
        second = commit(self.repository, "b.txt", "two\n", "second\n\nbody line", name=PRIVATE_NAME, email=PRIVATE_EMAIL)
        commits = hook.read_commits(self.repository, [second], self.environment)
        self.assertEqual(len(commits), 1)
        self.assertEqual((commits[0].author_name, commits[0].committer_email), (PRIVATE_NAME, PRIVATE_EMAIL))
        self.assertIn("body line", commits[0].message)

    def test_private_term_added_and_later_removed_is_still_found_in_history(self):
        leaked = commit(self.repository, "notes/b.txt", f"path of {PRIVATE_NAME.upper()} here\n", "second")
        cleaned = commit(self.repository, "notes/b.txt", "clean\n", "third")
        problems = hook.history_problems(
            self.repository, [leaked, cleaned], terms("unrelated-term", PRIVATE_NAME), self.environment
        )
        self.assertEqual(len(problems), 2)
        self.assertTrue(all("第 2 项" in problem for problem in problems))
        self.assertTrue(any(leaked[:7] in problem for problem in problems))
        self.assertFalse(any(PRIVATE_NAME.lower() in problem.lower() for problem in problems))

    def test_terms_with_punctuation_are_matched_literally(self):
        second = commit(self.repository, "b.txt", "mail privateXperson+home@mailXexample\n", "second")
        self.assertEqual(hook.history_problems(self.repository, [second], terms(PRIVATE_EMAIL), self.environment), [])
        third = commit(self.repository, "c.bin", b"\x00\x01" + PRIVATE_EMAIL.encode() + b"\x00", "third")
        self.assertEqual(len(hook.history_problems(self.repository, [third], terms(PRIVATE_EMAIL), self.environment)), 1)

    def test_term_in_the_root_commit_is_found(self):
        other = self.root / "fresh"
        subprocess.run(["git", "init", "-q", "-b", "main", str(other)], check=True, env=git_environment())
        root_commit = commit(other, "a.txt", f"{PRIVATE_NAME}\n", "root")
        self.assertEqual(len(hook.history_problems(other, [root_commit], terms(PRIVATE_NAME), self.environment)), 1)

    def test_commits_that_add_or_change_non_public_paths_are_refused(self):
        added = commit(self.repository, "docs/verification/v9-task/steps.log", "one\n", "second")
        changed = commit(self.repository, "docs/verification/v9-task/steps.log", "two\n", "third")
        other = commit(self.repository, "docs/superpowers/specs/x-design.md", "x\n", "fourth")
        single = commit(self.repository, "Docs/V3-Requirements.md", "x\n", "fifth")
        problems = hook.non_public_path_problems(self.repository, [added, changed, other, single], self.environment)
        self.assertEqual(len(problems), 4)
        for sha, path in (
            (added, "docs/verification"), (changed, "docs/verification"), (other, "docs/superpowers"),
            (single, "docs/v3-requirements.md"),
        ):
            with self.subTest(path=path, sha=sha[:7]):
                self.assertTrue(any(sha[:7] in problem and path in problem for problem in problems), problems)

    def test_every_non_public_path_is_refused(self):
        for path in hook.NON_PUBLIC_PATHS:
            name = path if path.endswith(".md") else f"{path}/note.md"
            added = commit(self.repository, name, "x\n", f"add {path}")
            with self.subTest(path=path):
                problems = hook.non_public_path_problems(self.repository, [added], self.environment)
                self.assertEqual(len(problems), 1)
                self.assertIn(path, problems[0])

    def test_public_documents_and_similar_names_are_not_refused(self):
        shas = [
            commit(self.repository, "docs/adr/0099-example.md", "x\n", "adr"),
            commit(self.repository, "docs/user-guide.md", "x\n", "guide"),
            commit(self.repository, "docs/verification-notes.md", "x\n", "similar name"),
            commit(self.repository, "src/docs/verification/a.txt", "x\n", "other folder"),
        ]
        self.assertEqual(hook.non_public_path_problems(self.repository, shas, self.environment), [])

    def test_commit_that_only_deletes_non_public_paths_is_not_refused(self):
        added = commit(self.repository, "docs/security/review.md", "x\n", "second")
        (self.repository / "docs/security/review.md").unlink()
        deleted = commit(self.repository, "b.txt", "two\n", "third")
        problems = hook.non_public_path_problems(self.repository, [added, deleted], self.environment)
        self.assertEqual(len(problems), 1)
        self.assertIn(added[:7], problems[0])

    def test_non_public_path_in_the_root_commit_is_found(self):
        other = self.root / "fresh"
        subprocess.run(["git", "init", "-q", "-b", "main", str(other)], check=True, env=git_environment())
        root_commit = commit(other, "docs/observed-issues.md", "x\n", "root")
        self.assertEqual(len(hook.non_public_path_problems(other, [root_commit], self.environment)), 1)

    def test_no_commits_mean_no_non_public_path_search(self):
        self.assertEqual(hook.non_public_path_problems(self.repository, [], self.environment), [])

    def test_no_commits_and_no_terms_mean_no_search(self):
        self.assertEqual(hook.history_problems(self.repository, [], terms(PRIVATE_NAME), self.environment), [])
        self.assertEqual(hook.history_problems(self.repository, [self.first], [], self.environment), [])


class CheckTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.remote = self.root / "remote.git"
        self.repository = self.root / "work"
        subprocess.run(["git", "init", "--bare", "-q", str(self.remote)], check=True, env=git_environment())
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repository)], check=True, env=git_environment())
        git(self.repository, "remote", "add", "origin", str(self.remote))
        self.terms_path = self.root / "terms.txt"
        self.terms_path.write_text(f"{PRIVATE_NAME}\n{PRIVATE_EMAIL}\n", encoding="utf-8")
        self.tree_checks = []

    def check(self, head, remote_ref="refs/heads/main", tree_problems=()):
        def working_tree(repository):
            self.tree_checks.append(repository)
            return list(tree_problems)

        return hook.check(
            self.repository,
            "origin",
            f"refs/heads/main {head} {remote_ref} {ZERO}\n",
            environ={**git_environment(), "USERNAME": "runneradmin", "AZERLATOR_PRIVATE_TERMS": str(self.terms_path)},
            home=self.root,
            working_tree=working_tree,
        )

    def test_clean_push_passes_and_runs_the_working_tree_checks(self):
        head = commit(self.repository, "a.txt", "one\n", "first")
        self.assertEqual(self.check(head), [])
        self.assertEqual(self.tree_checks, [self.repository])

    def test_every_kind_of_problem_is_reported_together(self):
        commit(self.repository, "a.txt", f"{PRIVATE_NAME}\n", "first")
        head = commit(self.repository, "b.txt", "two\n", "second", name=PRIVATE_NAME, email=PRIVATE_EMAIL)
        problems = self.check(head, "refs/heads/claude/work", tree_problems=["工作树检查没有通过"])
        text = "\n".join(problems)
        self.assertIn("refs/heads/claude/work", text)
        self.assertIn("noreply", text)
        self.assertIn("工作树检查没有通过", text)
        self.assertGreaterEqual(len(problems), 5)
        self.assertNotIn(PRIVATE_NAME.lower(), text.lower())
        self.assertNotIn(PRIVATE_EMAIL, text)

    def test_push_with_a_non_public_path_is_refused(self):
        commit(self.repository, "docs/verification/v9-task.md", "x\n", "first")
        head = commit(self.repository, "a.txt", "one\n", "second")
        problems = self.check(head)
        self.assertEqual(len(problems), 1)
        self.assertIn("docs/verification", problems[0])
        self.assertIn("不公开", problems[0])

    def test_missing_terms_file_is_a_problem_before_anything_else_runs(self):
        head = commit(self.repository, "a.txt", "one\n", "first")
        self.terms_path.unlink()
        problems = self.check(head)
        self.assertEqual(len(problems), 1)
        self.assertEqual(self.tree_checks, [])

    def test_deleting_a_remote_branch_needs_no_checks_of_commits(self):
        commit(self.repository, "a.txt", "one\n", "first", name=PRIVATE_NAME, email=PRIVATE_EMAIL)
        problems = hook.check(
            self.repository,
            "origin",
            f"(delete) {ZERO} refs/heads/claude/old {'c' * 40}\n",
            environ={**git_environment(), "USERNAME": "runneradmin", "AZERLATOR_PRIVATE_TERMS": str(self.terms_path)},
            home=self.root,
            working_tree=lambda repository: [],
        )
        self.assertEqual(problems, [])


class MainTests(unittest.TestCase):
    def test_reports_problems_and_exits_with_one(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = hook.main(["origin", "url"], stdin=io.StringIO("broken line\n"))
        self.assertEqual(code, 1)
        self.assertIn("推送已中止", output.getvalue())


class ReportTests(unittest.TestCase):
    def test_short_lists_are_shown_in_full(self):
        self.assertEqual(hook.report_lines(["a", "b"]), ["a", "b", "推送已中止：推送前检查发现 2 个问题"])

    def test_long_lists_are_cut_with_a_count_of_the_rest(self):
        problems = [f"问题 {index}" for index in range(hook.MAXIMUM_SHOWN + 25)]
        lines = hook.report_lines(problems)
        self.assertEqual(lines[: hook.MAXIMUM_SHOWN], problems[: hook.MAXIMUM_SHOWN])
        self.assertIn("25", lines[-2])
        self.assertIn(str(len(problems)), lines[-1])
        self.assertEqual(len(lines), hook.MAXIMUM_SHOWN + 2)


class HookFileTests(unittest.TestCase):
    HOOK = ROOT / ".githooks/pre-push"

    def test_hook_is_a_shell_script_with_line_feeds_that_runs_the_python_check(self):
        data = self.HOOK.read_bytes()
        self.assertTrue(data.startswith(b"#!/bin/sh\n"))
        self.assertNotIn(b"\r", data)
        text = data.decode("utf-8")
        self.assertIn("tools/pre_push_check.py", text)
        self.assertIn('"$@"', text)
        self.assertEqual([line for line in text.splitlines()[1:] if line.lstrip().startswith("#")], [])

    def test_hook_keeps_line_feeds_on_every_computer(self):
        self.assertIn(".githooks/* text eol=lf", (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines())

    def test_hook_is_stored_as_executable(self):
        try:
            completed = subprocess.run(
                ["git", "ls-files", "-s", ".githooks/pre-push"], cwd=ROOT, check=True, capture_output=True
            )
        except (OSError, subprocess.CalledProcessError) as error:
            self.skipTest(f"git is not available: {error}")
        listing = completed.stdout.decode("utf-8")
        if not listing:
            self.skipTest("the hook is not in the git index here")
        self.assertTrue(listing.startswith("100755 "), listing)

    def test_working_tree_check_runs_the_privacy_tests(self):
        self.assertEqual(hook.WORKING_TREE_TESTS, ("tests.test_repository_privacy", "tests.test_public_documents"))
        for name in hook.WORKING_TREE_TESTS:
            with self.subTest(test=name):
                self.assertTrue((ROOT / f"{name.replace('.', '/')}.py").is_file())


if __name__ == "__main__":
    unittest.main()
