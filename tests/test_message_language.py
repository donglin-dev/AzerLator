import unittest

from azerlator.languages import TargetLanguage
from azerlator.message_language import CERTAIN, confidence, needs_no_translation

ZH, ZH_HANT, JA, KO, ES, PT = TargetLanguage


class MessageLanguageTests(unittest.TestCase):
    def assert_confidence(self, expected, target, *messages):
        for text in messages:
            with self.subTest(text=text, target=target):
                self.assertEqual(confidence(text, target), expected)
                self.assertIs(needs_no_translation(text, target), expected == CERTAIN)

    def test_chinese_is_certain_for_both_written_forms(self):
        for target in (ZH, ZH_HANT):
            self.assert_confidence(100, target, "有人去血色吗", "有人要打血色嗎", "谢谢老板", "没蓝了",
                                   "RFC 缺个奶，来吗", "收 [Linen Cloth] 有的密我，谢谢")

    def test_one_hint_is_not_enough(self):
        self.assert_confidence(50, ZH, "来个奶", "有人島", "會津", "頰")

    def test_kanji_only_japanese_is_sent_for_a_chinese_player(self):
        self.assert_confidence(0, ZH, "大丈夫", "在庫無", "準備完了", "回復不能、魔力零", "帰還", "好的", "笑死")

    def test_unknown_latin_words_are_sent(self):
        self.assert_confidence(0, ZH, "谢谢 dude", "ty 谢谢", "危险 trap ahead 小心", "谢谢 señor",
                               "lol the tank just said 等一下 and went afk")
        self.assert_confidence(0, JA, "omg すごい", "goodnight おやすみ")
        self.assert_confidence(0, KO, "gg 수고", "thx 감사합니다")

    def test_japanese(self):
        self.assert_confidence(100, JA, "了解です", "帰還", "経験者優遇")
        self.assert_confidence(50, JA, "ノ", "SFK行く人")
        self.assert_confidence(0, JA, "準備完了", "谢谢ですね", "有人去血色吗", "감사합니다")

    def test_korean(self):
        self.assert_confidence(100, KO, "탱 구해요", "ㅋㅋㅋ")
        self.assert_confidence(0, KO, "sm ㄱ?", "有人去血色吗", "了解です")

    def test_other_scripts_are_sent(self):
        self.assert_confidence(0, ZH, "谢谢 спасибо", "是ㄇ谢谢", "了解です", "감사합니다", "thanks", "[Linen Cloth]")

    def test_spanish(self):
        self.assert_confidence(100, ES, "necesito ayuda", "¿dónde están?", "la mision esta en westfall",
                               "gracias a todos, nos vemos mañana")
        self.assert_confidence(50, ES, "gracias", "necesito heal para sm")
        self.assert_confidence(0, ES, "vamos", "no", "y", "preciso de ajuda", "não sei", "ciao a tutti", "谢谢老板")

    def test_portuguese(self):
        self.assert_confidence(100, PT, "preciso de ajuda", "não sei", "obrigado galera", "a missao fica em westfall")
        self.assert_confidence(50, PT, "valeu mano")
        self.assert_confidence(0, PT, "vamos", "no", "necesito ayuda", "¿dónde están?", "ciao a tutti", "谢谢老板")

    def test_english_is_sent_for_spanish_and_portuguese_players(self):
        for target in (ES, PT):
            self.assert_confidence(0, target, "need heal if lock", "mucho damage", "muchas gracias bro",
                                   "come here", "no")

    def test_two_unknown_words_in_a_row_are_sent(self):
        self.assert_confidence(0, ES, "gracias por la ayuda hermano, server restarts soon",
                               "hermano necesito ayuda, dragon behind")
        self.assert_confidence(0, PT, "preciso de ajuda aqui agora, ninja looter")
        self.assert_confidence(100, ES, "necesito ayuda con zorblax aqui", "necesito ayuda en tanaris stormwind zf",
                               "necesito ayuda con [Dragon Behind Sword] hermano")

    def test_messages_without_letters(self):
        for target in TargetLanguage:
            for text, expected in (("1", True), ("+1", True), ("???", True), ("39", False), ("666", False)):
                with self.subTest(text=text, target=target):
                    self.assertIs(needs_no_translation(text, target), expected)


if __name__ == "__main__":
    unittest.main()
