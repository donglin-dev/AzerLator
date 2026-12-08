import re
import unittest
from re import _constants, _parser

from azerlator import (
    abbreviations,
    game_glossary,
    game_shorthand,
    message_language,
    translation,
)

BACKTRACKING = {_constants.MAX_REPEAT, _constants.MIN_REPEAT}


def patterns_in(value):
    if isinstance(value, re.Pattern):
        yield value
    elif isinstance(value, tuple | list):
        for item in value:
            yield from patterns_in(item)


def branches(node):
    for item in node if isinstance(node, tuple | list | _parser.SubPattern) else ():
        if isinstance(item, _parser.SubPattern):
            yield item
        else:
            yield from branches(item)


def repeats_inside_repeats(node, inside=False):
    for operation, argument in node:
        endless = operation in BACKTRACKING and argument[1] is _constants.MAXREPEAT
        if endless and inside:
            return True
        if any(repeats_inside_repeats(branch, inside or endless) for branch in branches((argument,))):
            return True
    return False


class ChatPatternTests(unittest.TestCase):
    def test_the_check_finds_a_repeat_inside_a_repeat(self):
        self.assertTrue(repeats_inside_repeats(_parser.parse(r"(?:a|[!.]+)+$")))
        self.assertFalse(repeats_inside_repeats(_parser.parse(r"(?:a|[!.])+b*$")))

    def test_no_chat_pattern_can_backtrack_endlessly(self):
        for module in (abbreviations, game_glossary, game_shorthand, message_language, translation):
            for name, value in vars(module).items():
                for pattern in patterns_in(value):
                    with self.subTest(module=module.__name__, name=name, pattern=pattern.pattern):
                        self.assertFalse(repeats_inside_repeats(_parser.parse(pattern.pattern, pattern.flags)))


if __name__ == "__main__":
    unittest.main()
