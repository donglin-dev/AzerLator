import unittest

from azerlator.game_shorthand import expand
from azerlator.game_words import CHAT_WORDS, GAME_WORDS

CASES = {
    "LF1M tank for SM then good to go": "looking for 1 more tank player for Scarlet Monastery then good to go",
    "LF2M tank and dps": "looking for 2 more tank player and DPS players",
    "LF1M tanks": "looking for 1 more tanks",
    "our tank left the group": "our tank left the group",
    "WTS [SM Key] x20 5s each pst": "want to sell [SM Key] x20 5 silver each please whisper me",
    "raid 8pm PST": "raid 8pm PST",
    "raid 8:30 pst": "raid 8:30 pst",
    "need 2 dps for deadmines": "need 2 DPS players for the Deadmines",
    "need 2 dps for the deadmines": "need 2 DPS players for the Deadmines",
    "my dps is low": "my dps is low",
    "im doing 300 dps": "im doing 300 dps",
    "lol that wipe was my bad": "haha that total party kill was my bad",
    "if we wipe run back": "if we wipe run back",
    "healer oom, wait a sec": "healer is out of mana, wait a sec",
    "brb afk 2 min": "I will be right back 2 min",
    "omw, can someone rez me": "on my way, can someone resurrect me",
    "ty sm": "thank you so much",
    "TY SM": "thank you so much",
    "THX SM guys": "thank you so much guys",
    "thank you SM": "thank you so much",
    "Thanks SM": "thank you so much",
    "THANK U SM": "thank you so much",
    "LOVE U SM": "LOVE you SM",
    "TY ALL SM": "thank you ALL SM",
    "DM me": "DM me",
    "can u kick the next heal": "can you interrupt the next heal",
    "los dos estamos aqui": "los dos estamos aqui",
    "来个dps LFM": "来个dps LFM",
}

KEPT = (
    "is this server PST or EST?", "raid starts 8 p.m. PST", "raid at noon PST",
    "pst", "what time do we need to be on PST",
    "this sword is only 5 dps", "that axe is 3 dps better", "+4 dps upgrade", "need dps gear", "need 2 dps trinkets",
    "my tank and dps gear", "i have 5 dps",
    "we got the boss LFG!!!", "we got the boss LFG", "LFG boys", "LFG! raid is down",
    "SORRY, MISS YOU GUYS SM",
    "join discord.gg/lfm now", "see https://example.com/brb-afk", "dont afk", "afk bot over there", "no afk people",
    "join VC on discord", "10s left on cd, wait", "add me to friends", "need to unlock the door", "ah ok, makes sense",
    "lets drink beer", "i need a back up tank", "DM me", "what IF he leaves", "kick him", "kick the healer",
    "that ring adds 5 stamina", "that adds 5 stamina", "install the add-on", "need cc this run", "no cc that pull",
    "dont break the sheep the priest got", "whats the strat", "anyone know strat?", "new pc for gaming", "my pc on fire",
    "raid starts in an hr", "raid again next hr", "raid in half hr", "this is a sham", "ask the gl", "i need heals",
    "need ST dps", "make a u-turn", "the U.S. servers", "WB soon?", "can i port to you", "cooking cod to eat",
    "my hearth is on cooldown", "paying for a boost in my 20s", "5g wifi is bad", "raid needs 200 SR", "mt friend",
    "BS is full", "HS is ready", "can a rogue open a lock for me", "DC is far away",
    "i need 1 more quest and gtg", "dont pull for 10s need to sell", "got OT tonight cant raid", "drop MT totem",
    "this raid has HR?", "is the bag HR? need loot", "need dps to stop", "Mara is online", "atm machine", "I AM IN ST LOUIS NEED FOOD",
    "monsters inc is a good movie", "talk to GL", "GL, where are you", "im GL", "is GL on?", "need to finish this quest then gtg", "we gtg need sleep",
    "VC is down, need to relog", "LFG but VC required", "JUMP IN IF HE CAN", "STAY IN IF HEALER DIES",
    "pull boss to SW corner", "wait 10s, buying water", "boss enrages at 30s dont buy anything", "stunned for 4s each",
    "respawn each 30s", "need heals!", "tank need heals", "need dps on skull", "tank and dps the boss", "anyone got strat?",
    "wp at 45 60", "the epic wp", "im an RN", "at the atm getting cash", "o resto do grupo ta vindo", "le resto est ferme", "MS or OS?", "aoe heal now", "working OT today", "im out, back up in a sec", "he left the group 2x",
    "priest can MC the boss", "go to the SW corner", "in og wow", "i have a lock on my chest",
)
OTHER_LANGUAGES = (
    "tengo que ir u otro dia para la mazmorra", "alguien para hacer la mazmorra? need u", "np amigo, gracias por la ayuda",
    "alguem para fazer a masmorra? np", "ich bin gleich da und np", "los dos para SM", "je suis pas la, brb", "LFM para la mazmorra SM",
    "não tenho 5g agora", "¿alguien LFM?",
)
SPELLED_OUT = {
    "LFM raid tonight 8pm PST": "looking for more players raid tonight 8pm PST",
    "healer needed pst": "healer needed please whisper me",
    "need healer pst": "need healer please whisper me",
    "selling ore 5g pst": "selling ore 5 gold please whisper me",
    "wtb [Copper Bar] pst with price": "want to buy [Copper Bar] please whisper me with price",
    "LFM SM need healer and dps pst":
        "looking for more players Scarlet Monastery need healer and DPS players please whisper me",
    "LF2M dps SFK": "looking for 2 more DPS players Shadowfang Keep",
    "need dps": "need DPS players",
    "need 2 dps players": "need 2 DPS players",
    "LFG rfc 15 warrior": "looking for a group Ragefire Chasm 15 warrior",
    "healer LFG deadmines": "healer looking for a group the Deadmines",
    "afk 2 min": "away for a moment 2 min",
    "afk": "away for a moment",
    "im afk": "im away for a moment",
    "the tank is afk": "the tank is away for a moment",
    "he went afk": "he went away for a moment",
    "anyone up for SM?": "anyone up for Scarlet Monastery?",
    "ty for the inv": "thank you for the invite",
    "can u inv me pls": "can you invite me please",
    "my inv is full": "my inventory is full",
    "sry gtg dinner": "sorry I have to go dinner",
    "i gtg soon": "i have to go soon",
    "LF1M tank WC then gtg": "looking for 1 more tank player Wailing Caverns then ready to go",
    "need a lock for summs": "need a warlock for summons",
    "pally bubble hearthed lmao": "paladin turned invincible and teleported home haha",
    "pat inc, back up": "patrol incoming, move back",
    "hunter ninja pulled again": "hunter again started the fight without asking",
    "who ninja pulled": "who started the fight without asking",
    "he ninja'd the sword": "he stole the sword",
    "my sword got ninja'd": "my sword got stolen",
    "u got ninja'd": "you got robbed",
    "MC raid, HR on binding": "Molten Core raid, already reserved: binding",
    "what lvl r u": "what level are you",
    "u r late": "you are late",
    "resto sham LFG rfc": "restoration shaman looking for a group Ragefire Chasm",
    "cod it to me": "mail it to me with payment on delivery",
    "ony pug, bag HR, rest ms>os": "Onyxia temporary group, bag is already reserved, for all other items main role has priority over second role",
    "MC raid, HR binding": "Molten Core raid, already reserved: binding",
    "ony raid, nothing HR": "Onyxia raid, nothing is reserved",
    "ZG raid 2SR": "Zul'Gurub raid 2 item reservations per player",
    "LF port to IF, tipping 50s": "looking for magic portal to Ironforge, tipping 50 silver",
    "WTB runecloth 1g50s per stack": "want to buy runecloth 1 gold 50 silver per stack",
    "selling arcanite xmute, your mats, 2g": "selling arcanite transmute, your materials, 2 gold",
    "WTS SM boosts": "want to sell Scarlet Monastery power leveling runs",
    "healer has aggro": "healer is being attacked by monsters",
    "i have aggro": "monsters are attacking me",
    "dont pull aggro": "dont attract the monsters' attention",
    "kick the heal pls": "interrupt the heal please",
    "LoS it around the corner": "hide around the corner",
    "sheep moon, sap square": "polymorph moon, stun square",
    "cc the mage": "disable the mage",
    "any1 lvling in STV? ally ganking me": "anyone leveling in Stranglethorn Vale? ally ambushing and killing me",
    "he's afk, kick him": "he's away for a moment, kick him",
    "what IF we go to IF": "what IF we go to Ironforge",
    "idk tbh, ask ur guild": "I don't know to be honest, ask your guild",
    "ur welcome": "you are welcome",
    "u rdy? mobs respawn fast": "you ready? monsters respawn fast",
    "anyone for VC? need dps": "anyone for the Deadmines? need DPS players",
    "lockbox 225, can u open": "lockbox 225, can you open",
    "10g per hr farming": "10 gold per hr farming",
    "omg grats on lvl 60!": "omg congratulations on level 60!",
    "who pulled those adds lol": "who pulled those extra monsters haha",
    "kill the add first": "kill the extra monster first",
    "OT pick up the adds, MT stay on boss": "second tank player attack the extra monsters, main tank player stay on boss",
    "ill be back in 10 min, hearthing": "ill be back in 10 min, teleporting home",
    "mats for pots are cheap on AH atm": "materials for potions are cheap on the auction house at the moment",
    "thats bis for rogues": "thats the best gear for rogues",
    "rogue LFG SM": "rogue looking for a group Scarlet Monastery",
    "can a mage make water pls": "can a mage make water please",
    "bring fire res pots": "bring fire resistance potions",
    "can u res me? im near the gy": "can you resurrect me? im near the graveyard",
    "need heals and 2 dps for mara": "need healer and 2 DPS players for Maraudon",
    "5g for the boe": "5 gold for the tradable gear",
    "see u at the fp": "see you at the flight point",
    "any1 boosting? need xp": "anyone carrying low level players? need experience",
    "my healer dc'd, w8": "my healer disconnected, wait",
    "np, gl with ur quest": "no problem, good luck with your quest",
    "im lom, drinking": "im low on mana, drinking water",
    "dont dot the sheep": "do not use poison or curses on the sheep",
    "GDKP MC tonight": "Molten Core gold auction raid tonight",
    "GDKP MC tonight, 5k g min bid": "Molten Core gold auction raid tonight, 5 thousand gold min bid",
    "k u can come in 5 min": "k you can come in 5 min",
    "haha top dps is a pro, y u mad": "haha top dps is a pro, y you mad",
    "LF tank, must be on VC": "looking for tank, must be on VC",
    "LFM UBRS need priest for MC": "looking for more players Upper Blackrock Spire need priest for MC",
    "need healer for MC tonight": "need healer for Molten Core tonight",
    "tank got MC'd in bwl": "tank got MC'd in Blackwing Lair",
    "LF priest with MC": "looking for priest with MC",
    "zg raid HR nothing": "Zul'Gurub raid nothing is reserved",
    "gdkp mc tonight": "Molten Core gold auction raid tonight",
    "need 1 more and gtg": "need 1 more and ready to go",
    "ur late": "you are late",
    "dont ninja pull": "dont start the fight without asking",
    "LFM BWL bag is not HR": "looking for more players Blackwing Lair bag is not reserved",
    "LFM BWL we dont HR": "looking for more players Blackwing Lair we dont HR",
    "lesser inv pots": "lesser invisibility potions",
    "LFM mara need heals": "looking for more players Maraudon need healer",
    "gg wp all": "good game, well played all",
    "ok gl": "ok good luck",
    "im busy rn": "im busy right now",
    "drinking": "drinking water",
    "GDKP tonight, pst": "gold auction raid tonight, pst",
    "LF1M GDKP, pst": "looking for 1 more gold auction raid, please whisper me",
    "meet at the xroads": "meet at the Crossroads",
    "LF alch": "looking for alchemist",
    "alch 300": "alchemy 300",
    "LFM strat": "looking for more players Stratholme",
    "im good, wb u": "im good, what about you",
    "pc on this sword": "price check on this sword",
    "ore 5g ea": "ore 5 gold each",
    "aoe them": "area damage them",
}


class GameShorthandTests(unittest.TestCase):
    def test_words_with_another_possible_meaning_are_kept(self):
        for text in KEPT:
            with self.subTest(text=text):
                self.assertEqual(expand(text), text)

    def test_other_languages_are_kept(self):
        for text in OTHER_LANGUAGES:
            with self.subTest(text=text):
                self.assertEqual(expand(text), text)

    def test_every_word_is_spelled_out_alone_and_kept_inside_other_words(self):
        for short, full in (CHAT_WORDS | GAME_WORDS).items():
            with self.subTest(short=short):
                self.assertEqual(expand(f"we {short} here"), f"we {full} here")
                self.assertEqual(expand(f"[{short}] x{short}x"), f"[{short}] x{short}x")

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
