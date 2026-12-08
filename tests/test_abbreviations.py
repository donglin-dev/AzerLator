import unittest
from time import perf_counter

from azerlator.abbreviations import (
    ENTRIES,
    LISTENERS,
    NEVER_COMBINED,
    TRANSLATIONS,
    lookup,
)
from azerlator.languages import TargetLanguage
from azerlator.translation import TranslationResult

COMBINED = {
    "ty guys": "谢谢", "ty :)": "谢谢", "thanks everyone!!": "谢谢", "gg ty": "打得好，谢谢",
    "lol ty": "哈哈，谢谢", "sry brb": "抱歉，马上回来", "ty, gn": "谢谢，晚安", "no ty": "不用了，谢谢",
    "No, thanks!": "不用了，谢谢", "res me pls": "请复活我", "pat inc": "巡逻怪来了", "gz man <3": "恭喜",
    "gg tyyy all": "打得好，谢谢", "ty thx": "谢谢", "np :D": "不客气", "hi o/": "你好", "ok 1 sec": "好，等一下",
    "sorry not ready": "抱歉，还没好", "GG! ty. gn": "打得好，谢谢，晚安", "lol lol lol lol": "哈哈",
}
WHOLE = {
    "ty for the run": "谢谢组队", "ty for the boost": "谢谢带我", "ty for the inv": "谢谢邀请", "ty all": "谢谢大家",
    "hey guys": "大家好", "sry gtg": "我得走了", "healer oom": "治疗没蓝了", "lvl?": "多少级？", "where are you ??": "在哪？",
    "rdy ?": "准备好了吗？", "good to go": "准备好了", "wrong chat": "发错频道了", "im back": "我回来了", "no worries": "没事", "where?": "在哪？", "dc": "掉线了",
}
SENT = (
    "wc", "go left", "no heal", "ready go", "r u", "nice try", "ty for nothing", "lol?", "gg ty brb gn", "all", "guys",
    "bb", "gtg", "kick", "wipe", "+", "1", "right", "run", "pull", "f", "g2g", "1s", "ya", "yo", "need heals", "go ahead",
    "lets go", "anytime", "damn", "add", "later", "coming", "re", "fs", "no lol", "stop lol", "gg ty?", "ty for",
    "inv all", "res all", "buff everyone", "heal friend", "share all", "no man", "dont stop", "not sure", ":)", "<3", ", ,",
    "heal", "back!", "almost there", "drinking", "drink", "got it all", "exactly 1 min", "bio brb", "kkk", "kkkkk", "ur welcome",
)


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
        for text in ("kick", "bb", "gtg", "wipe", "+", "1", "", "   ", "!!!", "?"):
            self.assertIsNone(lookup(text), text)

    def test_every_written_form_in_the_spec_is_matched(self):
        forms = ("ty", "thx", "thanks", "tyvm", "ty all", "ty4g", "tyfg", "np", "no prob", "yw",
                 "sry", "sorry", "mb", "nm", "nvm", "pls", "plz", "hi", "hello", "hey", "o/",
                 "bye", "cya", "gn", "wb", "brb", "afk", "bio", "omw", "otw", "1 sec", "sec",
                 "1 min", "k", "kk", "ok", "okay", "ye", "yea", "yep", "yes", "no", "nope",
                 "ofc", "idk", "ikr", "rdy", "ready", "r", "rdy?", "ready?", "r?", "go",
                 "gogo", "go go", "inc", "oom", "inv", "inv pls", "inv plz", "gg", "gg wp",
                 "wp", "gj", "nice", "gz", "grats", "gratz", "congrats", "gl", "gl hf", "lol",
                 "lmao", "rofl", "xd", "omg", "wtf", "rip")
        for form in forms:
            self.assertIsNotNone(lookup(form), form)

    def test_known_phrases_are_put_together(self):
        for text, expected in COMBINED.items():
            with self.subTest(text=text):
                self.assertEqual(getattr(lookup(text), "text", None), expected)

    def test_longer_phrases_have_their_own_translation(self):
        for text, expected in WHOLE.items():
            with self.subTest(text=text):
                self.assertEqual(getattr(lookup(text), "text", None), expected)

    def test_unclear_messages_are_left_to_the_translation_service(self):
        for text in SENT:
            with self.subTest(text=text):
                self.assertIsNone(lookup(text))

    def test_long_runs_of_marks_are_read_quickly(self):
        for text in ("LFM ZG" + "!" * 60 + " need healer", "guys" + "." * 200 + " where are you", "a" + " :)" * 60 + "q",
                     "gz" + "~!" * 100 + "x", "?" * 200 + "x", " xd" * 70 + "y", "ty " * 80):
            with self.subTest(text=text[:20]):
                started = perf_counter()
                lookup(text)
                self.assertLess(perf_counter() - started, 0.2)

    def test_are_you_is_not_explained_as_ready(self):
        self.assertEqual(lookup("where r u?").term_explanation, "u = you")
        self.assertEqual(lookup("r?").term_explanation, "r = ready")

    def test_combined_phrases_follow_the_target_language(self):
        self.assertEqual(lookup("gg ty", TargetLanguage.JA).text, "ナイスゲーム、ありがとう")
        self.assertEqual(lookup("gg ty", TargetLanguage.ES).text, "buena partida, gracias")
        self.assertEqual(lookup("gg ty").term_explanation, "gg = good game，ty = thank you")
        self.assertEqual(lookup("ty ty").term_explanation, "ty = thank you")

    def test_every_form_is_written_once_and_can_be_found(self):
        forms = [form for forms, _translations in ENTRIES for form in forms]
        self.assertEqual(sorted(forms), sorted(set(forms)))
        self.assertGreater(len(forms), 350)
        for form in forms:
            with self.subTest(form=form):
                self.assertEqual(lookup(form).text, TRANSLATIONS[form][0])

    def test_words_kept_apart_are_known_forms(self):
        self.assertLessEqual(NEVER_COMBINED, TRANSLATIONS.keys())
        self.assertFalse(LISTENERS & TRANSLATIONS.keys())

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
