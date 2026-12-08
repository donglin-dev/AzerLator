import unittest

from azerlator.game_glossary import GLOSSARY, MAX_TERMS, relevant

EXAMPLES = {
    "HR": "ony pug, bag HR", "SR": "MC tonight, 2SR", "MS>OS": "rest ms>os", "+1": "MC raid, +1 loot", "GDKP": "gdkp tonight",
    "BoE": "who got the boe", "BoP": "is it BoP?", "BiS": "thats bis for rogues", "ninja": "he ninja looted it",
    "need": "need or greed?", "pass": "pass, i have better", "LF1M": "LF1M tank", "gtg": "LF1M tank then gtg",
    "summs": "need a lock for summs", "pug": "its a pug", "boost": "any1 boosting SM?", "carry": "we are carrying him",
    "layer": "layer pls", "SS": "SS the healer before we pull", "pat": "watch the pat", "inc": "2 inc", "adds": "who pulled those adds",
    "OT": "OT pick it up", "MT": "MT stay on boss", "LoM": "im lom", "sap": "sap square", "sheep": "sheep moon", "kite": "ill kite it",
    "sunder": "wait for sunder x5", "last pull": "last pull then i gotta log", "WC": "anyone for WC?", "VC": "LFM VC",
    "DM": "LFM DM need tank", "SM": "LFM SM", "ST": "ST run?", "BRD": "lf brd group", "UBRS": "ubrs need key", "IF": "port to IF",
    "SW": "meet in SW", "FP": "see u at the fp", "pst": "WTS ore pst", "x40 2s each": "WTS [Linen Cloth] x40 2s each",
    "your mats": "2g, your mats", "xmute": "selling arcanite xmute", "LFW": "enchanter LFW", "COD": "COD it to me",
    "PC": "PC on this sword", "fort": "fort pls", "MotW": "motw pls", "HS": "HS pls", "LoS": "LoS it", "kick": "kick the heal",
    "OOM": "oom", "aggro": "he has aggro", "wipe": "we wiped, sorry, wipe it", "rez": "rez me", "CC": "cc the mage",
}
ORDINARY = (
    "how is everyone today", "if you go, i go too", "what is the best way to the bank", "my pc is slow", "i was in class today",
    "the mt. is high", "st patrick", "thank you so much", "he is in the house",
)


class GameGlossaryTests(unittest.TestCase):
    def named(self, text):
        return {entry.partition(": ")[0]: entry for entry in relevant(text)}

    def test_each_term_has_a_message_that_brings_it_up(self):
        self.assertEqual(EXAMPLES.keys(), {entry.partition(": ")[0] for _pattern, entry in GLOSSARY})
        for name, message in EXAMPLES.items():
            with self.subTest(name=name):
                self.assertIn(name, self.named(message))

    def test_ordinary_messages_bring_up_nothing(self):
        for text in ORDINARY:
            with self.subTest(text=text):
                self.assertEqual(relevant(text), [])
        self.assertNotIn("HR", self.named("10g per hr farming"))
        self.assertIn("HR", self.named("bag hr, rest ms>os"))
        self.assertNotIn("SS", self.named("sending an ss of my gear"))
        for name, text in (
            ("FP", "my fps is terrible"), ("HR", "raid in 1 HR"), ("pst", "raid at 8 pm PST"), ("BiS", "bis morgen"),
            ("adds", "add 10g and its yours"), ("summs", "sum gold pls"), ("x40 2s each", "x2 10s stun"),
            ("x40 2s each", "5s each then swap"), ("PC", "new PC for gaming"),
        ):
            with self.subTest(text=text):
                self.assertNotIn(name, self.named(text))
        self.assertIn("Blessing of Protection", self.named("BoP the healer!")["BoP"])
        self.assertNotIn("pass", self.named("i pass by the bank"))

    def test_loot_rules_are_explained_in_the_order_they_appear(self):
        terms = relevant("ony pug, bag HR, rest ms>os")
        self.assertEqual([term.partition(": ")[0] for term in terms], ["pug", "HR", "MS>OS"])

    def test_confusing_terms_say_what_they_do_not_mean(self):
        self.assertIn("nobody else can roll", self.named("bag HR")["HR"])
        self.assertIn("Soulstone", self.named("SS the healer before we pull")["SS"])
        price = self.named("WTS [Linen Cloth] x40 2s each")["x40 2s each"]
        self.assertIn("not 40 stacks", price)
        self.assertIn("2 silver", price)
        self.assertIn("not a dungeon run", self.named("last pull then i gotta log")["last pull"])

    def test_every_entry_is_one_short_sentence(self):
        for _pattern, entry in GLOSSARY:
            with self.subTest(entry=entry):
                self.assertLessEqual(len(entry.split()), 25)

    def test_a_crowded_message_is_limited(self):
        crowded = " ".join(EXAMPLES.values())
        self.assertEqual(len(relevant(crowded)), MAX_TERMS)


if __name__ == "__main__":
    unittest.main()
