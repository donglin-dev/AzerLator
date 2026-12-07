import unittest

from azerlator.game_shorthand import expand

CASES = {
    "LF1M tank for SM then good to go": "looking for 1 more tank player for Scarlet Monastery then good to go",
    "LF2M tank and dps": "looking for 2 more tank player and damage dealers",
    "LF1M tanks": "looking for 1 more tanks",
    "our tank left the group": "our tank left the group",
    "WTS [SM Key] x20 5s each pst": "want to sell [SM Key] x20 5s each please whisper me",
    "raid 8pm PST": "raid 8pm PST",
    "raid 8:30 pst": "raid 8:30 pst",
    "need 2 dps for deadmines": "need 2 damage dealers for the Deadmines",
    "need 2 dps for the deadmines": "need 2 damage dealers for the Deadmines",
    "my dps is low": "my dps is low",
    "im doing 300 dps": "im doing 300 dps",
    "lol that wipe was my bad": "lol that total party kill was my bad",
    "if we wipe run back": "if we wipe run back",
    "healer oom, wait a sec": "healer is out of mana, wait a sec",
    "brb afk 2 min": "I will be right back 2 min",
    "omw, can someone rez me": "on my way, can someone resurrect me",
    "ty sm": "ty sm",
    "TY SM": "TY SM",
    "THX SM guys": "THX SM guys",
    "thank you SM": "thank you SM",
    "Thanks SM": "Thanks SM",
    "DM me": "DM me",
    "can u kick the next heal": "can u kick the next heal",
    "los dos estamos aqui": "los dos estamos aqui",
    "来个dps LFM": "来个dps LFM",
}


class GameShorthandTests(unittest.TestCase):
    def test_clear_shorthand_is_spelled_out_and_the_rest_is_kept(self):
        for original, expected in CASES.items():
            with self.subTest(original=original):
                self.assertEqual(expand(original), expected)


if __name__ == "__main__":
    unittest.main()
