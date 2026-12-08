import re
from dataclasses import dataclass
from unicodedata import combining, normalize

from azerlator.game_words import CHAT_WORDS, GAME_WORDS
from azerlator.message_language import ONLY_PORTUGUESE, ONLY_SPANISH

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
TRADE_OR_GROUP = r"\b(?:wts|wtb|wtt|lf|lfm|lfg|lf\d+m|selling|buying|each|price|need(?:ed|s)?|raid|gdkp|\d+ ?[gsc])\b"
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
    r"on|the|this|that|it|him|her|them|down|first|faster|to stop|to wait|upgrades?|increase|boost|buffs?|food|check|meters?|specs?|class|classes|builds?|rotation)\b)"
)
TRADE = (
    r"\b(?:wts|wtb|wtt|selling|buying|sell|buy|each|ea|price|stacks?|obo|cod|mats|fee|tips?|tipping|paying|pay|cost|"
    r"bid|buyout|auction|ah)\b"
)
GROUP = (
    r"\b(?:lf|lfm|lfg|lf\d+m|need|run|runs|group|grp|dungeon|quest|tank|healer|heals|dps|anyone|any1|boost|boosting|"
    r"summ?s?|inv)\b"
)
RAID_WORDS = (
    "lf", "lfm", r"lf\d+m", "bwl", "ony", "onyxia", "zg", r"aq\d*", "naxx", "raid", "pug", "gdkp", "ms", "os", "sr", "ubrs",
    "rolls?", "boes?", "loot", "reserved?",
)
RAID = rf"\b(?:mc|{'|'.join(RAID_WORDS)})\b"
RAID_NIGHT = rf"\b(?:tonight|tomorrow|runs?|{'|'.join(RAID_WORDS)})\b"
MARKED_TARGET = r"(?:it|him|her|them|the|moon|square|star|diamond|triangle|circle|skull|cross|x)\b"
TARGET = rf"(?:{MARKED_TARGET}|(?:that|this|left|right|mage|priest|caster|one|add)\b)"
AFTER_A_CLASS = r"(?=\s*(?:$|[,.!?/&+]|(?:and|or|for|to|lfg|lf|pst|here|pls|plz)\b|\d))"
AFTER_A_PLACE = r"(?=\s*(?:$|[,.!?]|(?:from|pls|plz|please|for|and|or|now)\b))"
END_OF_REMARK = r"(?=\s*(?:$|[,.!?]))"
START_OF_REMARK = r"(?:^|(?<=[,.!?] ))"
TOWARDS = r"\b(to|in|at|from|near|outside)"
ALCOHOL = r"\b(?:beer|ale|wine|rum|drunk)\b"
SECONDS = (
    r"\b(?:seconds?|cds?|cooldown|cast|lasts?|left|every|stun|stunned|tick|buff|wait|respawns?|enrages?|swap|pull|in \d+s|each \d+s)\b|"
    r"\b(?:my|the|lvl|level|mid|low|high|early|late) \d+s\b"
)
HURT = r"\b(?:i|we|u|you|they|really|tank|mage|rogue|warrior|hunter|pet|dps) needs? heals\b"
MIND_CONTROL = (
    r"\bmc (?:him|her|it|the|them|that|mobs?|adds?)\b|\bmc'|"
    r"\bpriests? (?:for|to|can|will) mc\b|\b(?:got|get|gets|getting|by|break|dispel|use|be|with) mc"
)
ALL_CAPITALS = r"(?-i:^[^a-z]*$)"
HOURS = r"\b(?:per|an?|next|last|half|every|each|this|few|couple|happy|\d+) ?hrs?\b"


@dataclass(frozen=True)
class Rule:
    pattern: str
    replacement: str
    only_with: str = ""
    never_with: str = ""


CONTEXT_RULES = (
    Rule(r"\bgdkp mc\b", "Molten Core gold auction raid"),
    Rule(r"\bmara\b(?! (?:is|was|said|can|has|will)\b)", "Maraudon"),
    Rule(r"\bgdkp (bwl|ony|zg|aq20|aq40|naxx)\b", r"\1 gold auction raid"),
    Rule(r"\bgdkp\b", "gold auction raid"),
    Rule(r"\b(?:ty|thx|thank you|thank u|thanks) sm\b", "thank you so much"),
    Rule(r"\br (?=(?:u|you)\b)", "are "),
    Rule(r"\bu r\b", "you are"),
    Rule(r"\b(resto|enh|enhance|ele|lf|need) sham\b", r"\1 shaman"),
    Rule(r"\bwb (?:u|you)\b", "what about you"),
    Rule(r"^wb\b(?= (?:all|guys|man|bro|everyone)\b|\s*[!,])", "welcome back"),
    Rule(r"\bur (?=(?:welcome|good|the|a|not|so|too|awesome|amazing|funny|crazy|lucky|late|wrong|dead|kidding|fired|saying|ready|oom|gonna|going|missing)\b)", "you are "),
    Rule(rf"({START_OF_REMARK}|\b(?:ok|ty|np|well|lol|alright) )gl\b(?= (?:with|all|guys|man|bro)\b| on \w|\s*!|\s*$)", r"\1good luck"),
    Rule(r"\b(my|your|ur|full) inv\b", r"\1 inventory"),
    Rule(r"\binv(?= (?:is full|full|space|slots?)\b)", "inventory"),
    Rule(r"\binv(?= (?:pots?|potions?)\b)", "invisibility"),
    Rule(r"\bgg,? wp\b", "good game, well played"),
    Rule(r"(?-i:\brn\b)(?<!\ban rn)(?<!\ba rn)", "right now"),
    Rule(r"\batm\b(?<!the atm)(?<!an atm)(?! machine)", "at the moment"),
    Rule(r"\bresto (?=(?:druid|shaman|sham|spec|gear)\b)", "restoration "),
    Rule(r"\b(i|he|she|we|they|tank|healer|priest|mage|druid|just|sorry|sry) dc\b(?!')", r"\1 disconnected"),
    Rule(r"\b(?:dont|don't|stop) dot(?:ting)? (?=(?:the|it|him|them|that)\b)", "do not use poison or curses on "),
    Rule(r"\b(no|stop) dots\b", r"\1 damage over time spells"),
    Rule(r"^\s*drinking\b(?=\W*$)", "drinking water"),
    Rule(r"\bdrinking\b(?! \w)", "drinking water", only_with=r"\b(?:oom|lom|mana|pull|wait|sec)\b", never_with=ALCOHOL),
    Rule(r"\b(need to|gotta|have to) drink\b(?! \w)", r"\1 drink water", never_with=ALCOHOL),
    Rule(rf"{START_OF_REMARK}back up\b{END_OF_REMARK}", "move back"),
    Rule(r"\bpick up (?=(?:the |those )?adds?\b)", "attack "),
    Rule(r"\blos it (?=around\b|behind\b)", "hide "),
    Rule(r"\blos (?=around (?:the|a)\b|behind (?:the|a)\b)", "hide "),
    Rule(rf"\blos (?={MARKED_TARGET})", "break line of sight on "),
    Rule(r"\bboosting\b", "carrying low level players", only_with=GROUP),
    Rule(r"\b((?:wts|wtb|selling|buying|sell|buy) (?:\w+ )?)boosts?\b", r"\1power leveling runs"),
    Rule(r"\bbubble[ -]?hearthed\b", "turned invincible and teleported home"),
    Rule(r"\bganked\b", "ambushed and killed"),
    Rule(r"\bganking\b", "ambushing and killing"),
    Rule(r"\b(?:the )?rest (?:is )?ms ?(?:>|over) ?os\b", "for all other items main role has priority over second role"),
    Rule(r"\bms ?(?:>|over) ?os\b", "main role has priority over second role"),
    Rule(r"\bhr:? (?:nothing|none)\b", "nothing is reserved", only_with=RAID),
    Rule(r"\b(?:nothing|no) (?:is )?hrs?\b", "nothing is reserved", only_with=RAID, never_with=HOURS),
    Rule(r"\bnot hr(?:'?e?d)?\b", "not reserved", only_with=RAID, never_with=HOURS),
    Rule(r"\b(?!(?:dont|don't|never|no|any|what|whats|who|why|we|i|they|has)\b)(\w+) (?:is |are )?hr(?:'?e?d)?\b(?=\s*(?:$|[,.!]))",
         r"\1 is already reserved", only_with=RAID, never_with=HOURS),
    Rule(r"(?-i:\bHR\b)(?: on)?:? (?=[a-z]|$)", "already reserved: ", only_with=RAID, never_with=HOURS),
    Rule(r"\b1x? ?sr\b", "1 item reservation per player", only_with=RAID),
    Rule(r"\b([2-9])x? ?sr\b", r"\1 item reservations per player", only_with=RAID),
    Rule(r"\bninja(?:'?e?d)? pulled again\b", "again started the fight without asking"),
    Rule(r"\bninja(?:'?e?d)? pulled\b", "started the fight without asking"),
    Rule(r"\bninja pull(s|ing|)\b", r"start\1 the fight without asking"),
    Rule(r"\b(i|u|you|we|he|she|they) got ninja'?e?d\b", r"\1 got robbed"),
    Rule(r"\b(got|was|were) ninja'?e?d\b", r"\1 stolen"),
    Rule(r"\bninja'?e?d\b", "stole"),
    Rule(r"\b(?:the |a )?pats? inc\b", "patrol incoming"),
    Rule(r"\b(wait for|watch|watch for|watch out for|the|after) pat\b", r"\1 patrol"),
    Rule(r"\badds? inc\b", "more monsters incoming"),
    Rule(r"\b(the|more|two|three|those|these|kill|\d+) adds\b(?! (?:\d|up|to|a|an|some|more)\b)(?!-)", r"\1 extra monsters"),
    Rule(r"\b(the|that|last|kill) add\b(?!-)(?! (?:on|ons|button|me|him|her|us|them)\b)", r"\1 extra monster"),
    Rule(r"(?<!monsters )\binc\b", "incoming", never_with=TRADE),
    Rule(r"\bi (?:have|got) aggro\b", "monsters are attacking me"),
    Rule(r"\bhas aggro\b", "is being attacked by monsters"),
    Rule(r"\bpull(ed|ing|) aggro\b", r"attract\1 the monsters' attention"),
    Rule(r"\b(lose|lost|drop) aggro\b", r"\1 the monsters' attention"),
    Rule(r"\bkick (?=(?:the |his |her |that |next )*(?:heals?|cast|casts|bolt|spell|fear)\b)", "interrupt "),
    Rule(rf"\bsheep (?={TARGET})", "polymorph ", never_with=r"\b(?:the|a|my|your|ur|his|her|that|this|break|broke|black) sheep\b"),
    Rule(rf"\bsap (?={TARGET})", "stun ", never_with=r"\b(?:the|a|my|your|elemental|sticky) sap\b"),
    Rule(rf"\bcc (?={MARKED_TARGET})", "disable ", never_with=r"\b(?:need|no|more|any|some|for|have|the|with|without) cc\b"),
    Rule(r"\b(fire|frost|nature|shadow|arcane) res\b", r"\1 resistance"),
    Rule(r"\b(can (?:you|u|someone|anyone|any1)|pls|please|could you) res\b", r"\1 resurrect"),
    Rule(r"\bres (?=(?:me|him|her|pls|please|the)\b)", "resurrect "),
    Rule(rf"\b(a|any|need|lf|another|1|2) locks?\b{AFTER_A_CLASS}", r"\1 warlock",
         never_with=r"\b(?:lockbox\w*|lockpick\w*|picks?|open\w*|door|chest|key)\b"),
    Rule(rf"\b(lf|lf\d+m) heals\b{AFTER_A_CLASS}", r"\1 healer"),
    Rule(rf"\bneed heals\b{AFTER_A_CLASS}", "need healer", only_with=r"\b(?:lfm|lf\d+m|lfg)\b", never_with=HURT),
    Rule(r"\bneed heals(?= (?:and|for|or|pst)\b| ?[+&/])", "need healer", never_with=HURT),
    Rule(r"(?-i:\bMT\b)", "main tank player", never_with=rf"{TRADE}|\bmt totem\b"),
    Rule(r"(?-i:\bOT\b)", "second tank player", never_with=rf"{TRADE}|\b(?:work\w*|paid|hours?|shift|got ot)\b"),
    Rule(r"\b(sry|sorry|but),? (?:gtg|g2g)\b", r"\1 I have to go", never_with=r"\blf\d*m?\b"),
    Rule(r"\bi (?:gtg|g2g)\b", "i have to go"),
    Rule(r"\b(?:gtg|g2g)\b(?= (?:bye|cya|gn|soon|after|in \d+|for dinner|dinner|eat|sleep|to bed|to work)\b)", "I have to go",
         never_with=r"\b(?:lf\d*m?|need)\b"),
    Rule(r"\b(then|and|we are|we're) (?:gtg|g2g)\b", r"\1 ready to go",
         only_with=r"\blf\d+m\b|\bneed (?:\d )?(?:tank|healer|heals|dps)\b|\bneed (?:1|one) more (?:and|then)\b"),
    Rule(r"\b(on|in|at) ah\b", r"\1 the auction house"),
    Rule(r"\bthe ah\b", "the auction house"),
    Rule(rf"{TOWARDS} (?-i:IF)\b", r"\1 Ironforge", never_with=ALL_CAPITALS),
    Rule(rf"{TOWARDS} (?-i:SW)\b(?! (?:corner|side|of|part|end)\b)", r"\1 Stormwind", never_with=ALL_CAPITALS),
    Rule(rf"{TOWARDS} org\b", r"\1 Orgrimmar"),
    Rule(rf"{TOWARDS} og\b{AFTER_A_PLACE}", r"\1 Orgrimmar"),
    Rule(rf"{TOWARDS} (?-i:UC)\b", r"\1 Undercity"),
    Rule(rf"{TOWARDS} (?-i:TB)\b", r"\1 Thunder Bluff"),
    Rule(rf"{TOWARDS} (?-i:BB)\b", r"\1 Booty Bay"),
    Rule(r"(?-i:\bWC\b)", "Wailing Caverns", only_with=GROUP, never_with=r"\bwrong\b"),
    Rule(r"(?-i:\bVC\b)", "the Deadmines", only_with=GROUP,
         never_with=r"\b(?:discord|voice|join|mic|call|chat|(?:on|in|use|using|have|with) vc|vc (?:required|req|is|down|only|optional))\b"),
    Rule(r"(?-i:\bST\b)", "Sunken Temple", only_with=GROUP, never_with=r"\bst (?:dps|damage|dmg|heals?|healing|healer|threat|louis)\b"),
    Rule(r"(?-i:\bMC\b)", "Molten Core", only_with=RAID_NIGHT, never_with=MIND_CONTROL),
    Rule(r"\b(lfm|lfg|lf\d+m|runs?|for|to|doing) strat\b(?! for\b)", r"\1 Stratholme", only_with=GROUP,
         never_with=r"\b(?:ask\w*|looking|search\w*|waiting) for strat\b"),
    Rule(r"\bport(?:al)? (?=to\b)", "magic portal ",
         never_with=r"\b(?:i|ill|i'll|you|u|will|to|gonna|we|someone|anyone|any1|pls|please) port to\b"),
    Rule(r"\bcod ((?:it|them) to me|it|them|me)\b", r"mail \1 with payment on delivery"),
    Rule(rf"{START_OF_REMARK}pc (?=(?:on|for)\b)(?!for (?:sale|gaming))", "price check "),
    Rule(r"(?<=\d[gsc]) ea\b", " each"),
    Rule(r"\b(\d+(?:\.\d+)?)k ?g\b", r"\1 thousand gold"),
    Rule(r"\b(\d+)g ?(\d+)s\b", r"\1 gold \2 silver"),
    Rule(r"\b(\d+(?:\.\d+)?)g\b", r"\1 gold", never_with=r"\b(?:wifi|internet|network|phone|mobile|lte)\b"),
    Rule(r"\b(\d+)s\b", r"\1 silver", only_with=TRADE, never_with=SECONDS),
    Rule(r"\b(\d+)c\b", r"\1 copper", only_with=TRADE),
    Rule(r"\b(is|are|thats|that's|its|it's) bis\b", r"\1 the best gear"),
    Rule(r"\bhearthing\b", "teleporting home"),
    Rule(r"\bhearthed\b", "teleported home"),
    Rule(r"\b(ill|i'll|i will|gonna|to|just|can|and|then) hearth\b(?! ?stone)", r"\1 teleport home"),
    Rule(r"\b(lf|looking for|need|any|an) alch\b", r"\1 alchemist"),
    Rule(r"\balch\b", "alchemy"),
    Rule(r"\baoe\b(?! (?:heal|healing|heals|buff|fear|taunt|cc)\b)", "area damage"),
    Rule(r"\bthe (?=stockades\b|xroads\b)", ""),
)
RULES = (
    *CONTEXT_RULES,
    Rule(r"\bbrb,? afk\b|\bafk,? brb\b", "I will be right back"),
    Rule(r"\blf(\d+)m\b", r"looking for \1 more"),
    Rule(r"\blfm\b", "looking for more players"),
    Rule(r"\blfg\b(?!\s*!)", "looking for a group", only_with=GROUP_DETAIL),
    Rule(r"\bwts\b", "want to sell"),
    Rule(r"\bwtb\b", "want to buy"),
    Rule(r"\bpst\b", "please whisper me", only_with=TRADE_OR_GROUP, never_with=TIME_OF_DAY),
    Rule(rf"\b(need|need [1-9]|looking for \d+ more) dps\b(?: players)?{NOT_PLAYERS}", r"\1 DPS players"),
    Rule(rf"\b((?:healer|tank|heals) and(?: [1-9])?) dps\b(?: players)?{NOT_PLAYERS}", r"\1 DPS players"),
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


WORDS = GAME_WORDS | CHAT_WORDS
SHORT_WORD = re.compile(
    rf"(?<![\w'/-])(?:{'|'.join(re.escape(short) for short in sorted(WORDS, key=len, reverse=True))})(?![\w'/]|-\w)",
    re.IGNORECASE,
)
ALSO_ENGLISH = frozenset({
    "ali", "ate", "banda", "boa", "bom", "brother", "cobras", "con", "dale", "dao", "den", "dio", "dnd", "droga", "en", "forma",
    "genial", "haha", "hahaha", "han", "hay", "ia", "ja", "k", "kk", "kkk", "ladino", "latina", "latino", "latinos", "mal", "mama",
    "massa", "mia", "min", "mineral", "mis", "nas", "net", "ni", "nova", "okey", "os", "papa", "pas", "poe", "pro", "pronto",
    "pros", "reviver", "roles", "rs", "sale", "show", "sim", "solos", "su", "sus", "ta", "tan", "tempo", "ter", "tire", "top",
    "tri", "u", "um", "una", "ven", "vet", "vim", "vine", "y", "yo",
})
OTHER_LANGUAGE_WORDS = ((ONLY_SPANISH | ONLY_PORTUGUESE) - ALSO_ENGLISH) | {
    "que", "para", "por", "una", "uma", "los", "las", "del", "con", "com", "nao", "pero", "mas", "ich", "und", "der", "nicht",
    "ist", "das", "kein", "keine", "ein", "eine", "auch", "wir", "danke", "est", "pour", "avec", "dans", "vous", "les", "des", "une", "pas", "je",
    "suis", "mais", "merci",
}
OTHER_LANGUAGE_SIGNS = re.compile(r"[¿¡ñãõçß]", re.IGNORECASE)
OTHER_LANGUAGE_HINTS = 2


def expand(text: str) -> str:
    if EAST_ASIAN.search(text):
        return text
    parts = ITEM_NAME_OR_LINK.split(text)
    written = " ".join(parts[::2])
    if _in_another_language(written):
        return text
    for rule, pattern, only_with, never_with in COMPILED_RULES:
        if not only_with.search(written) or (rule.never_with and never_with.search(text)):
            continue
        for index in range(0, len(parts), 2):
            parts[index] = pattern.sub(rule.replacement, parts[index])
    for index in range(0, len(parts), 2):
        parts[index] = SHORT_WORD.sub(lambda found: WORDS[found[0].lower()], parts[index])
    return "".join(parts)


def _in_another_language(written: str) -> bool:
    plain = "".join(character for character in normalize("NFD", written.lower()) if not combining(character))
    words = sum(word in OTHER_LANGUAGE_WORDS for word in re.findall(r"[a-z]+", plain))
    return words + len(OTHER_LANGUAGE_SIGNS.findall(written)) >= OTHER_LANGUAGE_HINTS
