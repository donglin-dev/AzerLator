import re
from dataclasses import dataclass

DUNGEONS = {
    "deadmines": "the Deadmines",
    "rfc": "Ragefire Chasm",
    "sfk": "Shadowfang Keep",
    "bfd": "Blackfathom Deeps",
    "rfk": "Razorfen Kraul",
    "rfd": "Razorfen Downs",
    "gnomer": "Gnomeregan",
    "zf": "Zul'Farrak",
    "brd": "Blackrock Depths",
    "lbrs": "Lower Blackrock Spire",
    "ubrs": "Upper Blackrock Spire",
    "scholo": "Scholomance",
}
TRADE_OR_GROUP = r"\b(?:wts|wtb|wtt|lf|lfm|lfg|lf\d+m|selling|buying|each|price|need(?:ed|s)?|\d+ ?[gsc])\b"
TIME_OF_DAY = (
    r"\d:\d\d|\bp\.m|\ba\.m|"
    r"\b(?:\d* ?(?:am|pm)|est|cst|mst|edt|pdt|gmt|utc|time|server|starts?|noon|midnight|morning|evening|night|tonight|tomorrow)\b"
)
GROUP_DETAIL = (
    r"\b(?:\d+|tank|healer|heals|dps|warrior|priest|mage|druid|shaman|paladin|warlock|hunter|rogue|quest|elites?|dungeons?|"
    rf"sm|{'|'.join(DUNGEONS)})\b"
)
THANKS_OR_FEELINGS = r"\b(?:ty|tysm|tyvm|thx|thanks?|love|miss|sorry|appreciate|u)\b"
NOT_PLAYERS = (
    r"(?! (?:gear|items?|loot|weapons?|swords?|axes?|daggers?|maces?|staff|bows?|guns?|wands?|rings?|trinkets?|sets?|"
    r"upgrades?|increase|boost|buffs?|food|check|meters?|specs?|class|classes|builds?|rotation)\b)"
)


@dataclass(frozen=True)
class Rule:
    pattern: str
    replacement: str
    only_with: str = ""
    never_with: str = ""


RULES = (
    Rule(r"\bbrb,? afk\b|\bafk,? brb\b", "I will be right back"),
    Rule(r"\blf(\d+)m\b", r"looking for \1 more"),
    Rule(r"\blfm\b", "looking for more players"),
    Rule(r"\blfg\b(?!\s*!)", "looking for a group", only_with=GROUP_DETAIL),
    Rule(r"\bwts\b", "want to sell"),
    Rule(r"\bwtb\b", "want to buy"),
    Rule(r"\bpst\b", "please whisper me", only_with=TRADE_OR_GROUP, never_with=TIME_OF_DAY),
    Rule(rf"\b(need|need [1-9]|looking for \d+ more) dps\b{NOT_PLAYERS}", r"\1 damage dealers"),
    Rule(rf"\b(healer|tank|heals) and dps\b{NOT_PLAYERS}", r"\1 and damage dealers"),
    Rule(r"\b(looking for \d+ more tank)\b", r"\1 player"),
    Rule(r"\b(i'm|im|i am|we're|were|we are) oom\b", r"\1 out of mana"),
    Rule(r"\b(healer|tank|priest|mage|druid|shaman|paladin|warlock|hunter) oom\b", r"\1 is out of mana"),
    Rule(r"\boom\b", "out of mana"),
    Rule(r"\bomw\b", "on my way"),
    Rule(r"\bbrb\b", "be right back"),
    Rule(r"^(\s*)afk\b(?=\s*$|\s*[,.]| \d| for\b| a (?:sec|min|bit|moment)\b| (?:sec|min)\b)", r"\1away for a moment"),
    Rule(r"\b(i'm|im|i am|is|are|was|be|going|went|he's|hes|she's|shes) afk\b", r"\1 away for a moment"),
    Rule(r"\b(that|the|a|last|another) wipe\b", r"\1 total party kill"),
    Rule(r"\brez\b", "resurrect"),
    Rule(r"(?-i:\bSM\b)", "Scarlet Monastery", never_with=THANKS_OR_FEELINGS),
    Rule(r"\bthe (?=deadmines\b)", ""),
    *(Rule(rf"\b{short}\b", name) for short, name in DUNGEONS.items()),
)
COMPILED_RULES = tuple(
    (rule, *(re.compile(pattern, re.IGNORECASE) for pattern in (rule.pattern, rule.only_with, rule.never_with)))
    for rule in RULES
)
EAST_ASIAN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
ITEM_NAME_OR_LINK = re.compile(r"(\[[^\]]*\]|\S*[a-z]\.[a-z]\S*)", re.IGNORECASE)


def expand(text: str) -> str:
    if EAST_ASIAN.search(text):
        return text
    parts = ITEM_NAME_OR_LINK.split(text)
    written = " ".join(parts[::2])
    for rule, pattern, only_with, never_with in COMPILED_RULES:
        if not only_with.search(written) or (rule.never_with and never_with.search(text)):
            continue
        for index in range(0, len(parts), 2):
            parts[index] = pattern.sub(rule.replacement, parts[index])
    return "".join(parts)
