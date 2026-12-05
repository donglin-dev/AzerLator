import re
import threading
import tkinter as tk
import unittest
from pathlib import Path

from tk_case import TkCase

TESTS = Path(__file__).parent
ROOT_CREATION = re.compile(r"\bTk\(")
kept_elsewhere = []


def outcome_of(case):
    result = unittest.TestResult()
    case.run(result)
    return result


class Samples:
    class RootKeptElsewhere(TkCase):
        def test_root(self):
            kept_elsewhere.append(self.make_root())

    class ImageKeptElsewhere(TkCase):
        def test_root(self):
            kept_elsewhere.append(tk.PhotoImage(master=self.make_root(), width=1, height=1))

    class RootInCycles(TkCase):
        def test_root(self):
            self.root = self.make_root()
            self.root.owner = self
            self.variable = tk.StringVar(self.root)
            self.window = tk.Toplevel(self.root)
            self.window.after(60_000, self.fail)
            self.root.after(60_000, self.fail)
            self.second = tk.Tk()
            self.second.first = self.root
            self.root.update()

    class VariableTracedByItsOwnUser(TkCase):
        def test_root(self):
            value = tk.StringVar(self.make_root())
            value.trace_add("write", lambda *_trace: value.get())

    class RootAlreadyDestroyed(TkCase):
        def test_root(self):
            self.root = self.make_root()
            self.root.destroy()


class TkCaseTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(kept_elsewhere.clear)

    def test_root_referenced_after_the_test_fails_it(self):
        result = outcome_of(Samples.RootKeptElsewhere("test_root"))
        self.assertEqual(len(result.failures), 1)
        self.assertIn("RootKeptElsewhere.test_root still references 1 Tk root window(s)", result.failures[0][1])
        with self.assertRaises(tk.TclError):
            kept_elsewhere[0].winfo_exists()

    def test_image_referenced_after_the_test_fails_it(self):
        result = outcome_of(Samples.ImageKeptElsewhere("test_root"))
        self.assertEqual(len(result.failures), 1)
        self.assertIn("ImageKeptElsewhere.test_root left 1 reference(s) to a Tcl interpreter", result.failures[0][1])

    def test_roots_in_reference_cycles_are_destroyed_and_freed_on_the_main_thread(self):
        freed_on = []
        case = Samples.RootInCycles("test_root")
        release = tk.Variable.__del__

        def note_thread(variable):
            freed_on.append(threading.current_thread())
            release(variable)

        tk.Variable.__del__ = note_thread
        self.addCleanup(setattr, tk.Variable, "__del__", release)
        result = outcome_of(case)
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)
        self.assertEqual(freed_on, [threading.main_thread()])
        self.assertNotIn("root", vars(case))

    def test_variable_trace_left_in_place_does_not_keep_the_interpreter(self):
        result = outcome_of(Samples.VariableTracedByItsOwnUser("test_root"))
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)

    def test_root_destroyed_by_the_test_is_accepted(self):
        result = outcome_of(Samples.RootAlreadyDestroyed("test_root"))
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)


class RootCreationTests(unittest.TestCase):
    def test_test_files_create_roots_only_through_tk_case(self):
        direct = sorted(path.name for path in TESTS.glob("*.py")
                        if path.name not in {"tk_case.py", "test_tk_case.py"}
                        and ROOT_CREATION.search(path.read_text(encoding="utf-8")))
        self.assertEqual(direct, [])
