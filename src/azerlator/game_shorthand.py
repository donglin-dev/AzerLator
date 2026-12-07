import re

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
RULES = (
    (r"\bbrb,? afk\b|\bafk,? brb\b", "I will be right back"),
    (r"\blf(\d+)m\b", r"looking for \1 more"),
    (r"\blfm\b", "looking for more players"),
    (r"\blfg\b", "looking for a group"),
    (r"\bwts\b", "want to sell"),
    (r"\bwtb\b", "want to buy"),
    (r"(?<!\d )(?<!\d)(?<!am )(?<!pm )\bpst\b", "please whisper me"),
    (r"\b(need|looking for \d+ more|(?<![\d.])[1-9]) dps\b", r"\1 damage dealers"),
    (r"\b(healer|tank|heals) and dps\b", r"\1 and damage dealers"),
    (r"\b(looking for \d+ more tank)\b", r"\1 player"),
    (r"\b(i'm|im|i am|we're|were|we are) oom\b", r"\1 out of mana"),
    (r"\b(healer|tank|priest|mage|druid|shaman|paladin|warlock|hunter) oom\b", r"\1 is out of mana"),
    (r"\boom\b", "out of mana"),
    (r"\bomw\b", "on my way"),
    (r"\bbrb\b", "be right back"),
    (r"\bafk\b", "away for a moment"),
    (r"\b(that|the|a|last|another) wipe\b", r"\1 total party kill"),
    (r"\brez\b", "resurrect"),
    (r"(?<!\bty )(?<!\bthx )(?<!\byou )(?<!\bthanks )(?-i:\bSM\b)", "Scarlet Monastery"),
    (r"\bthe (?=deadmines\b)", ""),
    *((rf"\b{short}\b", name) for short, name in DUNGEONS.items()),
)
COMPILED_RULES = tuple((re.compile(pattern, re.IGNORECASE), replacement) for pattern, replacement in RULES)
EAST_ASIAN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
ITEM_NAME = re.compile(r"(\[[^\]]*\])")


def expand(text: str) -> str:
    if EAST_ASIAN.search(text):
        return text
    parts = ITEM_NAME.split(text)
    for index in range(0, len(parts), 2):
        for pattern, replacement in COMPILED_RULES:
            parts[index] = pattern.sub(replacement, parts[index])
    return "".join(parts)
