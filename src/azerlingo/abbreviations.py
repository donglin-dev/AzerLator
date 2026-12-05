import re

from azerlingo.languages import TargetLanguage
from azerlingo.translation import TranslationResult

ENTRIES = (
    (
        ("ty", "thx", "thanks"),
        ("谢谢", "謝謝", "ありがとう", "고마워요", "gracias", "obrigado"),
    ),
    (
        ("tyvm",),
        ("非常感谢", "非常感謝", "本当にありがとう", "정말 고마워요", "muchas gracias", "muito obrigado"),
    ),
    (
        ("ty all",),
        ("谢谢大家", "謝謝大家", "みんなありがとう", "모두 고마워요", "gracias a todos", "obrigado a todos"),
    ),
    (
        ("ty4g", "tyfg"),
        ("谢谢组队", "謝謝組隊", "パーティーありがとう", "파티 고마워요", "gracias por el grupo", "obrigado pelo grupo"),
    ),
    (
        ("np", "no prob"),
        ("不客气", "不客氣", "どういたしまして", "천만에요", "de nada", "de nada"),
    ),
    (
        ("yw",),
        ("不客气", "不客氣", "どういたしまして", "천만에요", "de nada", "de nada"),
    ),
    (
        ("sry", "sorry"),
        ("抱歉", "抱歉", "ごめん", "미안해요", "perdón", "desculpa"),
    ),
    (
        ("mb",),
        ("我的锅", "我的錯", "自分のミス", "내 실수예요", "fallo mío", "foi mal"),
    ),
    (
        ("nm", "nvm"),
        ("算了，没事", "算了，沒事", "気にしないで", "아니에요, 됐어요", "olvídalo", "deixa pra lá"),
    ),
    (
        ("pls", "plz"),
        ("拜托了", "拜託了", "お願い", "부탁해요", "por favor", "por favor"),
    ),
    (
        ("hi", "hello", "hey", "o/"),
        ("你好", "你好", "こんにちは", "안녕하세요", "hola", "olá"),
    ),
    (
        ("bye", "cya"),
        ("再见", "再見", "またね", "잘 가요", "adiós", "tchau"),
    ),
    (
        ("gn",),
        ("晚安", "晚安", "おやすみ", "잘 자요", "buenas noches", "boa noite"),
    ),
    (
        ("wb",),
        ("欢迎回来", "歡迎回來", "おかえり", "어서 와요", "bienvenido de nuevo", "bem-vindo de volta"),
    ),
    (
        ("brb",),
        ("马上回来", "馬上回來", "すぐ戻る", "금방 올게요", "ahora vuelvo", "já volto"),
    ),
    (
        ("afk",),
        ("暂离一下", "暫離一下", "少し離席", "잠시 자리 비울게요", "me ausento un momento", "vou ficar ausente um pouco"),
    ),
    (
        ("bio",),
        ("去趟厕所，马上回来", "去趟廁所，馬上回來", "トイレ、すぐ戻る", "화장실 다녀올게요", "voy al baño, ahora vuelvo", "vou ao banheiro, já volto"),
    ),
    (
        ("omw", "otw"),
        ("在路上了", "在路上了", "向かってる", "가는 중이에요", "voy en camino", "estou a caminho"),
    ),
    (
        ("1 sec", "sec"),
        ("等一下", "等一下", "ちょっと待って", "잠깐만요", "un segundo", "um segundo"),
    ),
    (
        ("1 min",),
        ("等一分钟", "等一分鐘", "1分待って", "1분만요", "un minuto", "um minuto"),
    ),
    (
        ("k", "kk", "ok", "okay"),
        ("好", "好", "OK", "좋아요", "vale", "ok"),
    ),
    (
        ("ye", "yea", "yep", "yes"),
        ("好的", "好的", "はい", "네", "sí", "sim"),
    ),
    (
        ("no", "nope"),
        ("不", "不", "いいえ", "아니요", "no", "não"),
    ),
    (
        ("ofc",),
        ("当然", "當然", "もちろん", "물론이죠", "por supuesto", "claro"),
    ),
    (
        ("idk",),
        ("不知道", "不知道", "わからない", "모르겠어요", "no sé", "não sei"),
    ),
    (
        ("ikr",),
        ("就是说啊", "就是說啊", "だよね", "그러니까요", "¿verdad?", "né?"),
    ),
    (
        ("wc",),
        ("发错频道了", "發錯頻道了", "チャンネルを間違えた", "채널을 잘못 썼어요", "canal equivocado", "canal errado"),
    ),
    (
        ("rdy", "ready", "r"),
        ("准备好了", "準備好了", "準備OK", "준비됐어요", "listo", "pronto"),
    ),
    (
        ("rdy?", "ready?", "r?"),
        ("准备好了吗？", "準備好了嗎？", "準備OK？", "준비됐어요?", "¿listos?", "prontos?"),
    ),
    (
        ("go", "gogo", "go go"),
        ("开始吧", "開始吧", "行こう", "시작해요", "vamos", "vamos"),
    ),
    (
        ("inc",),
        ("怪来了", "怪來了", "敵が来る", "몹이 와요", "vienen enemigos", "inimigos chegando"),
    ),
    (
        ("oom",),
        ("我没蓝了", "我沒魔了", "マナ切れ", "마나가 없어요", "sin maná", "sem mana"),
    ),
    (
        ("inv", "inv pls", "inv plz"),
        ("请邀请我组队", "請邀請我組隊", "パーティーに招待して", "파티에 초대해 주세요", "invítame al grupo", "me convida para o grupo"),
    ),
    (
        ("gg",),
        ("打得好", "打得好", "ナイスゲーム", "수고했어요", "buena partida", "bom jogo"),
    ),
    (
        ("gg wp",),
        ("打得好，漂亮", "打得好，漂亮", "ナイスゲーム、お見事", "수고했어요, 잘했어요", "buena partida, bien jugado", "bom jogo, jogou bem"),
    ),
    (
        ("wp",),
        ("漂亮", "漂亮", "お見事", "잘했어요", "bien jugado", "jogou bem"),
    ),
    (
        ("gj",),
        ("干得好", "幹得好", "よくやった", "잘했어요", "buen trabajo", "bom trabalho"),
    ),
    (
        ("nice",),
        ("漂亮", "漂亮", "ナイス", "좋아요", "genial", "boa"),
    ),
    (
        ("gz", "grats", "gratz", "congrats"),
        ("恭喜", "恭喜", "おめでとう", "축하해요", "felicidades", "parabéns"),
    ),
    (
        ("gl",),
        ("祝好运", "祝好運", "幸運を", "행운을 빌어요", "buena suerte", "boa sorte"),
    ),
    (
        ("gl hf",),
        ("祝好运，玩得开心", "祝好運，玩得開心", "幸運を、楽しんで", "행운을 빌어요, 즐겁게 해요", "buena suerte, diviértete", "boa sorte, divirta-se"),
    ),
    (
        ("lol", "lmao", "rofl", "xd"),
        ("哈哈", "哈哈", "（笑）", "ㅋㅋ", "jaja", "kkk"),
    ),
    (
        ("omg",),
        ("天哪", "天啊", "なんてこった", "세상에", "dios mío", "meu deus"),
    ),
    (
        ("wtf",),
        ("搞什么", "搞什麼", "なんだよ", "뭐야", "qué demonios", "que isso"),
    ),
    (
        ("rip",),
        ("寄了", "掛了", "やられた", "죽었네요", "se murió", "morreu"),
    ),
)

TRANSLATIONS = {form: translations for forms, translations in ENTRIES for form in forms}
COLUMN = {language: index for index, language in enumerate(TargetLanguage)}

EXPANSIONS = {
    "ty": "thank you",
    "thx": "thank you",
    "tyvm": "thank you very much",
    "ty4g": "thanks for the group",
    "tyfg": "thanks for the group",
    "np": "no problem",
    "prob": "problem",
    "yw": "you're welcome",
    "sry": "sorry",
    "mb": "my bad",
    "nm": "never mind",
    "nvm": "never mind",
    "pls": "please",
    "plz": "please",
    "cya": "see you",
    "gn": "good night",
    "wb": "welcome back",
    "brb": "be right back",
    "afk": "away from keyboard",
    "bio": "bio break",
    "omw": "on my way",
    "otw": "on the way",
    "sec": "second",
    "min": "minute",
    "ofc": "of course",
    "idk": "I don't know",
    "ikr": "I know, right",
    "wc": "wrong chat",
    "rdy": "ready",
    "r": "ready",
    "inc": "incoming",
    "oom": "out of mana",
    "inv": "invite",
    "gg": "good game",
    "wp": "well played",
    "gj": "good job",
    "gz": "congratulations",
    "grats": "congratulations",
    "gratz": "congratulations",
    "gl": "good luck",
    "hf": "have fun",
    "lol": "laughing out loud",
    "lmao": "laughing my ass off",
    "rofl": "rolling on the floor laughing",
    "omg": "oh my god",
    "wtf": "what the f***",
    "rip": "rest in peace",
}


DESCRIPTIONS = {
    "o/": ("挥手打招呼", "揮手打招呼", "手を振るあいさつ", "손을 흔드는 인사", "saludo con la mano", "aceno de saudação"),
    "xd": ("大笑的表情", "大笑的表情", "大笑いの顔文字", "크게 웃는 표정", "cara de risa", "rosto rindo"),
}
SEPARATORS = ("，", "，", "、", ", ", ", ", ", ")


def lookup(text: str, target: TargetLanguage = TargetLanguage.ZH_HANS) -> TranslationResult | None:
    form = re.sub(r"\s+", " ", re.sub(r"[\s!.]+$", "", text.strip().lower()))
    if form not in TRANSLATIONS:
        form = re.sub(r"([a-z])\1{2,}", r"\1", form)
    if form not in TRANSLATIONS:
        return None
    return TranslationResult(TRANSLATIONS[form][COLUMN[target]], explain(form, target))


def explain(form: str, target: TargetLanguage = TargetLanguage.ZH_HANS) -> str | None:
    column = COLUMN[target]
    explained = []
    for part in (part.removesuffix("?") for part in form.split(" ")):
        if part in EXPANSIONS:
            explained.append(f"{part} = {EXPANSIONS[part]}")
        elif part in DESCRIPTIONS:
            explained.append(f"{part} = {DESCRIPTIONS[part][column]}")
    return SEPARATORS[column].join(explained) or None
