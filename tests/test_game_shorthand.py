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

KEPT = (
    "is this server PST or EST?", "raid starts 8 p.m. PST", "raid at noon PST",
    "pst", "what time do we need to be on PST",
    "this sword is only 5 dps", "that axe is 3 dps better", "+4 dps upgrade", "need dps gear", "need 2 dps trinkets",
    "my tank and dps gear", "i have 5 dps",
    "we got the boss LFG!!!", "we got the boss LFG", "LFG boys", "LFG! raid is down",
    "LOVE U SM", "THANK U SM", "TY ALL SM", "SORRY, MISS YOU GUYS SM",
    "join discord.gg/lfm now", "see https://example.com/brb-afk", "dont afk", "afk bot over there", "no afk people",
)
SPELLED_OUT = {
    "LFM raid tonight 8pm PST": "looking for more players raid tonight 8pm PST",
    "healer needed pst": "healer needed please whisper me",
    "need healer pst": "need healer please whisper me",
    "selling ore 5g pst": "selling ore 5g please whisper me",
    "wtb [Copper Bar] pst with price": "want to buy [Copper Bar] please whisper me with price",
    "LFM SM need healer and dps pst":
        "looking for more players Scarlet Monastery need healer and damage dealers please whisper me",
    "LF2M dps SFK": "looking for 2 more damage dealers Shadowfang Keep",
    "need dps": "need damage dealers",
    "LFG rfc 15 warrior": "looking for a group Ragefire Chasm 15 warrior",
    "healer LFG deadmines": "healer looking for a group the Deadmines",
    "afk 2 min": "away for a moment 2 min",
    "afk": "away for a moment",
    "im afk": "im away for a moment",
    "the tank is afk": "the tank is away for a moment",
    "he went afk": "he went away for a moment",
    "anyone up for SM?": "anyone up for Scarlet Monastery?",
}


class GameShorthandTests(unittest.TestCase):
    def test_words_with_another_possible_meaning_are_kept(self):
        for text in KEPT:
            with self.subTest(text=text):
                self.assertEqual(expand(text), text)

    def test_shorthand_is_spelled_out_where_the_message_settles_it(self):
        for original, expected in SPELLED_OUT.items():
            with self.subTest(original=original):
                self.assertEqual(expand(original), expected)

    def test_clear_shorthand_is_spelled_out_and_the_rest_is_kept(self):
        for original, expected in CASES.items():
            with self.subTest(original=original):
                self.assertEqual(expand(original), expected)


if __name__ == "__main__":
    unittest.main()
