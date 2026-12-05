import unittest

from azerlator.abbreviations import ENTRIES, lookup
from azerlator.languages import TargetLanguage
from azerlator.translation import TranslationResult


class AbbreviationTests(unittest.TestCase):
    def test_matches_whole_message_ignoring_case_and_trailing_marks(self):
        self.assertEqual(lookup("  BRB!! "), TranslationResult("马上回来", "brb = be right back"))
        self.assertEqual(lookup("ty."), TranslationResult("谢谢", "ty = thank you"))

    def test_question_mark_selects_a_different_entry(self):
        self.assertEqual(lookup("rdy").text, "准备好了")
        self.assertEqual(lookup("rdy?").text, "准备好了吗？")

    def test_collapses_three_or_more_repeated_letters(self):
        self.assertEqual(lookup("tyyy").text, "谢谢")
        self.assertEqual(lookup("gzzz").text, "恭喜")
        self.assertEqual(lookup("gg").text, "打得好")

    def test_merges_inner_whitespace_and_explains_each_abbreviation(self):
        self.assertEqual(lookup("gg   wp"), TranslationResult(
            "打得好，漂亮", "gg = good game，wp = well played"))

    def test_complete_words_have_no_explanation(self):
        for text in ("thanks", "hello", "ok", "nice", "ready?", "congrats"):
            self.assertIsNone(lookup(text).term_explanation, text)

    def test_messages_outside_the_dictionary_are_not_matched(self):
        for text in ("ty for the run", "kick", "bb", "gtg", "wipe", "+", "1", "", "   ", "!!!", "?"):
            self.assertIsNone(lookup(text), text)

    def test_every_written_form_in_the_spec_is_matched(self):
        forms = ("ty", "thx", "thanks", "tyvm", "ty all", "ty4g", "tyfg", "np", "no prob", "yw",
                 "sry", "sorry", "mb", "nm", "nvm", "pls", "plz", "hi", "hello", "hey", "o/",
                 "bye", "cya", "gn", "wb", "brb", "afk", "bio", "omw", "otw", "1 sec", "sec",
                 "1 min", "k", "kk", "ok", "okay", "ye", "yea", "yep", "yes", "no", "nope",
                 "ofc", "idk", "ikr", "wc", "rdy", "ready", "r", "rdy?", "ready?", "r?", "go",
                 "gogo", "go go", "inc", "oom", "inv", "inv pls", "inv plz", "gg", "gg wp",
                 "wp", "gj", "nice", "gz", "grats", "gratz", "congrats", "gl", "gl hf", "lol",
                 "lmao", "rofl", "xd", "omg", "wtf", "rip")
        for form in forms:
            self.assertIsNotNone(lookup(form), form)

    def test_each_target_language_has_its_own_translation(self):
        expected = {
            TargetLanguage.ZH_HANS: ("马上回来", "谢谢"),
            TargetLanguage.ZH_HANT: ("馬上回來", "謝謝"),
            TargetLanguage.JA: ("すぐ戻る", "ありがとう"),
            TargetLanguage.KO: ("금방 올게요", "고마워요"),
            TargetLanguage.ES: ("ahora vuelvo", "gracias"),
            TargetLanguage.PT_BR: ("já volto", "obrigado"),
        }
        for target, (brb, thanks) in expected.items():
            with self.subTest(target=target.value):
                self.assertEqual(lookup("brb", target), TranslationResult(brb, "brb = be right back"))
                self.assertEqual(lookup("thanks", target), TranslationResult(thanks, None))

    def test_every_entry_is_translated_into_every_target_language(self):
        for forms, translations in ENTRIES:
            with self.subTest(forms=forms):
                self.assertEqual(len(translations), len(TargetLanguage))
                self.assertTrue(all(isinstance(text, str) and text.strip() for text in translations))

    def test_explanations_are_joined_in_the_target_language(self):
        self.assertEqual(lookup("gg wp", TargetLanguage.ZH_HANT).term_explanation, "gg = good game，wp = well played")
        self.assertEqual(lookup("gg wp", TargetLanguage.JA).term_explanation, "gg = good game、wp = well played")
        self.assertEqual(lookup("gg wp", TargetLanguage.ES).term_explanation, "gg = good game, wp = well played")

    def test_described_symbols_are_explained_in_the_target_language(self):
        self.assertEqual(lookup("o/").term_explanation, "o/ = 挥手打招呼")
        self.assertEqual(lookup("o/", TargetLanguage.ZH_HANT).term_explanation, "o/ = 揮手打招呼")
        self.assertEqual(lookup("o/", TargetLanguage.JA).term_explanation, "o/ = 手を振るあいさつ")
        self.assertEqual(lookup("xd", TargetLanguage.PT_BR).term_explanation, "xd = rosto rindo")


if __name__ == "__main__":
    unittest.main()
