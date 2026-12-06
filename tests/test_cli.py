import unittest

from azerlator.cli import Arguments, parse


class ParseTests(unittest.TestCase):
    def test_no_arguments(self):
        self.assertEqual(parse([]), Arguments())

    def test_each_flag(self):
        self.assertTrue(parse(["--background"]).background)
        self.assertTrue(parse(["--install-addon"]).install_addon)
        self.assertTrue(parse(["--quit"]).quit)
        self.assertTrue(parse(["--uninstall-cleanup"]).uninstall_cleanup)

    def test_combinations(self):
        result = parse(["--background", "--install-addon"])
        self.assertEqual(result, Arguments(background=True, install_addon=True))
        result = parse(["--uninstall-cleanup", "--delete-data"])
        self.assertEqual(result, Arguments(uninstall_cleanup=True, delete_data=True))

    def test_delete_data_order_does_not_matter(self):
        result = parse(["--delete-data", "--uninstall-cleanup"])
        self.assertTrue(result.delete_data and result.uninstall_cleanup)

    def test_unknown_option_rejected(self):
        with self.assertRaises(ValueError):
            parse(["--foo"])

    def test_mouse_helper_option_is_not_for_the_program_itself(self):
        with self.assertRaises(ValueError):
            parse(["--mouse-helper"])

    def test_positional_argument_rejected(self):
        with self.assertRaises(ValueError):
            parse(["C:\\x"])

    def test_delete_data_requires_uninstall_cleanup(self):
        with self.assertRaises(ValueError):
            parse(["--delete-data"])
        with self.assertRaises(ValueError):
            parse(["--background", "--delete-data"])
