import gc
import sys
import tkinter as tk
import unittest
import weakref
from unittest.mock import patch

UNITTEST_ATTRIBUTES = {"_outcome", "_tk_kept_attributes", "_tk_roots"}
PYTHON_COMMANDS = "[0-9]*"


def close_root(root):
    if is_open(root):
        for job in root.tk.call("after", "info"):
            root.tk.call("after", "cancel", job)
        root.destroy()
    for name in python_commands(root.tk):
        root.tk.createcommand(name, released_command)


def python_commands(interpreter):
    return interpreter.splitlist(interpreter.call("info", "commands", PYTHON_COMMANDS))


def delete_python_commands(interpreters):
    for interpreter in interpreters:
        for name in python_commands(interpreter):
            interpreter.deletecommand(name)


def is_open(root):
    try:
        return bool(root.winfo_exists())
    except tk.TclError:
        return False


def released_command(*_arguments):
    return None


def holders_of(interpreters):
    alone = [sys.getrefcount(item) for item in [object()]]
    return [sys.getrefcount(interpreter) - alone[0] for interpreter in interpreters]


class TkCase(unittest.TestCase):
    def run(self, result=None):
        self._tk_kept_attributes = set(vars(self)) | UNITTEST_ATTRIBUTES
        self._tk_roots = roots = []
        self.addCleanup(self._release_tk)
        create = tk.Tk.__init__

        def create_and_record(root, *arguments, **options):
            roots.append(root)
            create(root, *arguments, **options)

        with patch.object(tk.Tk, "__init__", create_and_record):
            return super().run(result)

    def make_root(self, *, withdrawn=True):
        root = tk.Tk()
        if withdrawn:
            root.withdraw()
        return root

    def close_root(self, root):
        close_root(root)

    def _release_tk(self):
        created = [root for root in self._tk_roots if hasattr(root, "tk")]
        watched = [weakref.ref(root) for root in created]
        interpreters = [root.tk for root in created]
        try:
            for root in created:
                close_root(root)
        finally:
            root = None
            created.clear()
            self._tk_roots.clear()
            for name in set(vars(self)) - self._tk_kept_attributes:
                delattr(self, name)
            gc.collect()
        delete_python_commands(interpreters)
        referenced = sum(reference() is not None for reference in watched)
        self.assertEqual(referenced, 0, f"{self.id()} still references {referenced} Tk root window(s) after cleanup")
        held = sum(holders_of(interpreters))
        self.assertEqual(held, 0, f"{self.id()} left {held} reference(s) to a Tcl interpreter after cleanup")
