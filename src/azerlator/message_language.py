import re
from itertools import pairwise
from unicodedata import combining, normalize

from azerlator.languages import TargetLanguage
from azerlator.message_vocabulary import (
    ENGLISH_WORDS,
    GAME_WORDS,
    OTHER_LATIN_WORDS,
    PORTUGUESE_WORDS,
    SPANISH_WORDS,
)

HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
KANA = re.compile(r"[\u3041-\u3096\u30a1-\u30fa\uff66-\uff6f\uff71-\uff9d]")
HANGUL = re.compile(r"[\u3131-\u318e\uac00-\ud7a3]")
LATIN_WORD = re.compile(r"[a-z]+")
OTHER_NATIVE_LETTER = re.compile(r"[\u3005\u309d\u309e\u30fc-\u30fe\uff70\uff9e\uff9f]")
NUMBER_SLANG = re.compile(r"\d{2}")
LINK_OR_MARKER = re.compile(r"\[[^\]]*\]|\{[^}]*\}|https?://\S+")
CERTAIN = 100
HINT = 50
CHARACTERS_PER_GAME_WORD = 2
KANA_IN_JAPANESE = 2
COMMON_JAPANESE_ENCODINGS = ("cp932",)
ALL_JAPANESE_ENCODINGS = ("cp932", "shift_jis_2004", "shift_jisx0213")
CHINESE_ENCODINGS = ("gb2312", "big5")
CHINESE_HINT_CHARACTERS = frozenset(
    "你您她它們這呢啊哦喔很沒來說什麼怎跟找啦啥哪讓會國學點對發變邊關團戰單寶蟲藥讀鐵歸當數實寫應廣擔擊拿與價參雙圖從樓"
    "氣獨畫盡經總續聲聽舊號處裝觀輕轉遲錢靈顯餘驗齊賣傳圍壓帶惡戲擇擴斷樂樣檢權歡殘滿溫燒營爭狀獎獵產盜眾禮絲綠縣咱哈嘿呀咧"
)
CHINESE_HINT_WORDS = (
    "可以", "有人", "等等", "一下", "我要", "我去", "我在", "我有", "我是", "謝謝", "就是", "都是", "都要", "也要", "不行",
    "走了", "好了", "到了", "死了", "收人", "下次", "一起", "回城", "在不在", "仇恨", "加油",
)
ONLY_SPANISH = SPANISH_WORDS - PORTUGUESE_WORDS - ENGLISH_WORDS - OTHER_LATIN_WORDS - GAME_WORDS
ONLY_PORTUGUESE = PORTUGUESE_WORDS - SPANISH_WORDS - ENGLISH_WORDS - OTHER_LATIN_WORDS - GAME_WORDS
ONLY_ENGLISH = ENGLISH_WORDS - SPANISH_WORDS - PORTUGUESE_WORDS - GAME_WORDS
SPANISH_SIGNS = re.compile(r"[ñ¿¡]")
PORTUGUESE_SIGNS = re.compile(r"[ãõ]")
LETTERS_COUNTED_AS_WORDS = frozenset("aeoyqkns")
KNOWN_SHARE = 0.6


def needs_no_translation(text: str, target: TargetLanguage) -> bool:
    if not any(character.isalpha() for character in text):
        return NUMBER_SLANG.search(text) is None
    return confidence(text, target) >= CERTAIN


def confidence(text: str, target: TargetLanguage) -> int:
    written = LINK_OR_MARKER.sub(" ", text).lower()
    match target:
        case TargetLanguage.ES:
            return _latin_confidence(written, SPANISH_WORDS, ONLY_SPANISH, ONLY_PORTUGUESE, SPANISH_SIGNS)
        case TargetLanguage.PT_BR:
            return _latin_confidence(written, PORTUGUESE_WORDS, ONLY_PORTUGUESE, ONLY_SPANISH, PORTUGUESE_SIGNS)
        case _:
            return _east_asian_confidence(written, target)


def _latin_confidence(
    written: str, vocabulary: frozenset[str], distinctive: frozenset[str], rival: frozenset[str], signs: re.Pattern[str],
) -> int:
    plain = "".join(character for character in normalize("NFD", written) if not combining(character))
    if any(character.isalpha() and not LATIN_WORD.match(character) for character in plain):
        return 0
    words = [word for word in LATIN_WORD.findall(plain) if len(word) > 1 or word in LETTERS_COUNTED_AS_WORDS]
    talk = [word for word in words if word not in GAME_WORDS]
    known = vocabulary | GAME_WORDS
    if not talk or (rival | ONLY_ENGLISH).intersection(words):
        return 0
    if sum(word in vocabulary for word in talk) < KNOWN_SHARE * len(talk):
        return 0
    if any(not known.intersection(pair) for pair in pairwise(words)):
        return 0
    hints = sum(len(word) > 1 for word in distinctive.intersection(talk)) + (signs.search(written) is not None)
    return min(CERTAIN, HINT * hints)


def _east_asian_confidence(written: str, target: TargetLanguage) -> int:
    han, kana, hangul = (pattern.findall(written) for pattern in (HAN, KANA, HANGUL))
    game_words = LATIN_WORD.findall(written)
    if not GAME_WORDS.issuperset(game_words) or _has_unknown_letter(written):
        return 0
    if len(han) + len(kana) + len(hangul) < max(1, CHARACTERS_PER_GAME_WORD * len(game_words)):
        return 0
    match target:
        case TargetLanguage.ZH_HANS | TargetLanguage.ZH_HANT:
            return 0 if kana or hangul else _chinese_confidence(written, han)
        case TargetLanguage.JA:
            return 0 if hangul or _chinese_confidence(written, han) else _japanese_confidence(han, kana, game_words)
        case _:
            return 0 if han or kana else CERTAIN


def _chinese_confidence(written: str, han: list[str]) -> int:
    characters = set(han)
    if any(not _exists_in(character, ALL_JAPANESE_ENCODINGS) for character in characters):
        return CERTAIN
    hints = sum(
        character in CHINESE_HINT_CHARACTERS or not _exists_in(character, COMMON_JAPANESE_ENCODINGS)
        for character in characters
    )
    hints += sum(word in written for word in CHINESE_HINT_WORDS)
    return min(CERTAIN, HINT * hints)


def _japanese_confidence(han: list[str], kana: list[str], game_words: list[str]) -> int:
    if kana:
        return CERTAIN if len(kana) >= KANA_IN_JAPANESE else HINT
    if game_words or all(_exists_in(character, CHINESE_ENCODINGS) for character in han):
        return 0
    return CERTAIN


def _has_unknown_letter(written: str) -> bool:
    return any(
        character.isalpha()
        and not any(pattern.match(character) for pattern in (HAN, KANA, HANGUL, LATIN_WORD, OTHER_NATIVE_LETTER))
        for character in written
    )


def _exists_in(character: str, encodings: tuple[str, ...]) -> bool:
    for encoding in encodings:
        try:
            character.encode(encoding)
        except UnicodeEncodeError:
            continue
        return True
    return False
