import re

from azerlator.languages import TargetLanguage
from azerlator.translation import TranslationResult

ENTRIES = (
    (
        ("ty", "thx", "thanks", "tks", "thank you", "thank u", "ty ty", "cheers"),
        ("谢谢", "謝謝", "ありがとう", "고마워요", "gracias", "obrigado"),
    ),
    (
        ("tyvm", "tysm", "ty sm", "thx a lot", "thanks a lot", "thank you so much", "thank you very much"),
        ("非常感谢", "非常感謝", "本当にありがとう", "정말 고마워요", "muchas gracias", "muito obrigado"),
    ),
    (
        ("ty all",),
        ("谢谢大家", "謝謝大家", "みんなありがとう", "모두 고마워요", "gracias a todos", "obrigado a todos"),
    ),
    (
        (
            "ty4g", "tyfg", "ty for group", "ty for the group", "thanks for the group", "thx for the group",
            "ty for grp", "ty for run", "ty for the run", "thanks for the run", "thx for the run",
        ),
        ("谢谢组队", "謝謝組隊", "パーティーありがとう", "파티 고마워요", "gracias por el grupo", "obrigado pelo grupo"),
    ),
    (
        ("np", "no prob", "npnp", "no problem", "no worries", "nw"),
        ("不客气", "不客氣", "どういたしまして", "천만에요", "de nada", "de nada"),
    ),
    (
        ("yw", "ur welcome", "you're welcome", "youre welcome"),
        ("不客气", "不客氣", "どういたしまして", "천만에요", "de nada", "de nada"),
    ),
    (
        ("sry", "sorry", "srry", "sry sry", "im sorry"),
        ("抱歉", "抱歉", "ごめん", "미안해요", "perdón", "desculpa"),
    ),
    (
        ("mb", "my bad", "my b"),
        ("我的锅", "我的錯", "自分のミス", "내 실수예요", "fallo mío", "foi mal"),
    ),
    (
        ("nm", "nvm", "never mind", "nevermind"),
        ("算了，没事", "算了，沒事", "気にしないで", "아니에요, 됐어요", "olvídalo", "deixa pra lá"),
    ),
    (
        ("pls", "plz"),
        ("拜托了", "拜託了", "お願い", "부탁해요", "por favor", "por favor"),
    ),
    (
        ("hi", "hello", "hey", "o/", "heya", "hiya", "\\o"),
        ("你好", "你好", "こんにちは", "안녕하세요", "hola", "olá"),
    ),
    (
        ("bye", "cya", "bye bye", "see ya", "see you", "take care", "l8r", "laters"),
        ("再见", "再見", "またね", "잘 가요", "adiós", "tchau"),
    ),
    (
        ("gn", "good night", "goodnight", "gnight"),
        ("晚安", "晚安", "おやすみ", "잘 자요", "buenas noches", "boa noite"),
    ),
    (
        ("wb", "welcome back"),
        ("欢迎回来", "歡迎回來", "おかえり", "어서 와요", "bienvenido de nuevo", "bem-vindo de volta"),
    ),
    (
        ("brb", "bbiab", "be right back"),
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
        ("omw", "otw", "on my way", "on the way"),
        ("在路上了", "在路上了", "向かってる", "가는 중이에요", "voy en camino", "estou a caminho"),
    ),
    (
        (
            "1 sec", "sec", "one sec", "1sec", "a sec", "w8", "wait", "hold", "hold on", "hang on", "one moment",
            "1 moment", "gimme a sec",
        ),
        ("等一下", "等一下", "ちょっと待って", "잠깐만요", "un segundo", "um segundo"),
    ),
    (
        ("1 min", "1min", "one min", "one minute", "1 minute"),
        ("等一分钟", "等一分鐘", "1分待って", "1분만요", "un minuto", "um minuto"),
    ),
    (
        ("k", "kk", "ok", "okay", "oki", "okey"),
        ("好", "好", "OK", "좋아요", "vale", "ok"),
    ),
    (
        ("ye", "yea", "yep", "yes", "yeah", "yup", "aye", "yup yup"),
        ("好的", "好的", "はい", "네", "sí", "sim"),
    ),
    (
        ("no", "nope"),
        ("不", "不", "いいえ", "아니요", "no", "não"),
    ),
    (
        ("ofc", "sure", "of course", "for sure"),
        ("当然", "當然", "もちろん", "물론이죠", "por supuesto", "claro"),
    ),
    (
        ("idk", "dunno", "no idea", "no clue", "i dont know", "i don't know"),
        ("不知道", "不知道", "わからない", "모르겠어요", "no sé", "não sei"),
    ),
    (
        ("ikr",),
        ("就是说啊", "就是說啊", "だよね", "그러니까요", "¿verdad?", "né?"),
    ),
    (
        ("rdy", "ready", "r", "rdy here", "im rdy", "im ready", "i'm ready", "good to go"),
        ("准备好了", "準備好了", "準備OK", "준비됐어요", "listo", "pronto"),
    ),
    (
        (
            "rdy?", "ready?", "r?", "everyone ready?", "everyone rdy?", "all rdy?", "all ready?", "we rdy?",
            "we ready?", "u rdy?", "u ready?", "you ready?", "good to go?",
        ),
        ("准备好了吗？", "準備好了嗎？", "準備OK？", "준비됐어요?", "¿listos?", "prontos?"),
    ),
    (
        ("go", "gogo", "go go", "gogogo"),
        ("开始吧", "開始吧", "行こう", "시작해요", "vamos", "vamos"),
    ),
    (
        ("inc",),
        ("怪来了", "怪來了", "敵が来る", "몹이 와요", "vienen enemigos", "inimigos chegando"),
    ),
    (
        ("oom", "im oom", "i'm oom", "no mana"),
        ("我没蓝了", "我沒魔了", "マナ切れ", "마나가 없어요", "sin maná", "sem mana"),
    ),
    (
        (
            "inv", "inv pls", "inv plz", "inv me", "invite", "invite me", "invite pls", "invite me pls",
            "inv me pls", "inv me plz",
        ),
        ("请邀请我组队", "請邀請我組隊", "パーティーに招待して", "파티에 초대해 주세요", "invítame al grupo", "me convida para o grupo"),
    ),
    (
        ("gg", "ggs", "good game"),
        ("打得好", "打得好", "ナイスゲーム", "수고했어요", "buena partida", "bom jogo"),
    ),
    (
        ("gg wp", "ggwp"),
        ("打得好，漂亮", "打得好，漂亮", "ナイスゲーム、お見事", "수고했어요, 잘했어요", "buena partida, bien jugado", "bom jogo, jogou bem"),
    ),
    (
        ("wp", "well played"),
        ("漂亮", "漂亮", "お見事", "잘했어요", "bien jugado", "jogou bem"),
    ),
    (
        ("gj", "good job", "great job", "well done", "nice job", "nice work"),
        ("干得好", "幹得好", "よくやった", "잘했어요", "buen trabajo", "bom trabalho"),
    ),
    (
        ("nice", "noice", "nice one"),
        ("漂亮", "漂亮", "ナイス", "좋아요", "genial", "boa"),
    ),
    (
        ("gz", "grats", "gratz", "congrats", "gzz", "congratz", "gratulations", "congratulations", "big gz"),
        ("恭喜", "恭喜", "おめでとう", "축하해요", "felicidades", "parabéns"),
    ),
    (
        ("gl", "good luck"),
        ("祝好运", "祝好運", "幸運を", "행운을 빌어요", "buena suerte", "boa sorte"),
    ),
    (
        ("gl hf", "glhf"),
        ("祝好运，玩得开心", "祝好運，玩得開心", "幸運を、楽しんで", "행운을 빌어요, 즐겁게 해요", "buena suerte, diviértete", "boa sorte, divirta-se"),
    ),
    (
        ("lol", "lmao", "rofl", "xd", "haha", "hahaha", "lmfao", "lul", "lolol", "kek", "hehe"),
        ("哈哈", "哈哈", "（笑）", "ㅋㅋ", "jaja", "kkk"),
    ),
    (
        ("omg", "omfg", "oh my god"),
        ("天哪", "天啊", "なんてこった", "세상에", "dios mío", "meu deus"),
    ),
    (
        ("wtf", "wth"),
        ("搞什么", "搞什麼", "なんだよ", "뭐야", "qué demonios", "que isso"),
    ),
    (
        ("rip",),
        ("寄了", "掛了", "やられた", "죽었네요", "se murió", "morreu"),
    ),
    (
        ("nty", "no ty", "no thx", "no thanks", "no thank you"),
        ("不用了，谢谢", "不用了，謝謝", "いいえ、大丈夫です", "괜찮아요, 고마워요", "no, gracias", "não, obrigado"),
    ),
    (
        ("ty for boost", "ty for the boost", "thanks for the boost"),
        ("谢谢带我", "謝謝帶我", "キャリーありがとう", "버스 고마워요", "gracias por el boost", "obrigado pelo boost"),
    ),
    (
        ("ty for inv", "ty for the inv", "ty for invite", "thanks for the inv", "thanks for the invite"),
        ("谢谢邀请", "謝謝邀請", "招待ありがとう", "초대 고마워요", "gracias por la invitación", "obrigado pelo convite"),
    ),
    (
        ("ty for help", "ty for the help", "thanks for the help", "thx for the help"),
        ("谢谢帮忙", "謝謝幫忙", "手伝ってくれてありがとう", "도와줘서 고마워요", "gracias por la ayuda", "obrigado pela ajuda"),
    ),
    (
        (
            "ty for buff", "ty for the buff", "ty for buffs", "ty for the buffs", "thanks for the buff",
            "thanks for the buffs",
        ),
        ("谢谢加状态", "謝謝加狀態", "バフありがとう", "버프 고마워요", "gracias por el beneficio", "obrigado pelo buff"),
    ),
    (
        ("ty for port", "ty for the port", "ty for the portal", "thanks for the port"),
        ("谢谢开传送门", "謝謝開傳送門", "ポータルありがとう", "차원문 고마워요", "gracias por el portal", "obrigado pelo portal"),
    ),
    (
        ("ty for summ", "ty for the summ", "ty for the summon", "thanks for the summon"),
        ("谢谢拉我", "謝謝拉我", "召喚ありがとう", "소환 고마워요", "gracias por la invocación", "obrigado pela invocação"),
    ),
    (
        ("its ok", "it's ok", "all good", "its fine", "it's fine"),
        ("没事", "沒事", "大丈夫", "괜찮아요", "no pasa nada", "tudo bem"),
    ),
    (
        ("no rush", "take your time", "take ur time"),
        ("不急，慢慢来", "不急，慢慢來", "ゆっくりでいいよ", "천천히 하세요", "sin prisa", "sem pressa"),
    ),
    (
        (
            "hi all", "hey all", "hello all", "hi guys", "hey guys", "hello guys", "hi everyone", "hey everyone",
            "hello everyone", "sup all",
        ),
        ("大家好", "大家好", "みんなこんにちは", "모두 안녕하세요", "hola a todos", "olá a todos"),
    ),
    (
        ("good morning",),
        ("早上好", "早安", "おはよう", "좋은 아침이에요", "buenos días", "bom dia"),
    ),
    (
        ("happy birthday", "hbd"),
        ("生日快乐", "生日快樂", "誕生日おめでとう", "생일 축하해요", "feliz cumpleaños", "feliz aniversário"),
    ),
    (
        ("bbl", "bbs", "be back later", "be back soon"),
        ("待会回来", "待會回來", "またあとで戻る", "이따 올게요", "vuelvo luego", "volto mais tarde"),
    ),
    (
        ("back", "im back", "i'm back"),
        ("我回来了", "我回來了", "戻った", "돌아왔어요", "ya volví", "voltei"),
    ),
    (
        (
            "gotta go", "i gtg", "i gotta go", "gtg bye", "gtg sry", "sry gtg", "sorry gtg", "gotta run",
            "got to go", "i have to go",
        ),
        ("我得走了", "我得走了", "もう行かないと", "이제 가야 해요", "tengo que irme", "tenho que ir"),
    ),
    (
        ("gotta log", "i gotta log", "gtg to bed", "logging", "logging off"),
        ("我得下线了", "我得下線了", "もう落ちるね", "이제 접속 종료해야 해요", "tengo que desconectarme", "tenho que deslogar"),
    ),
    (
        ("brt", "be right there", "almost there"),
        ("马上到", "馬上到", "すぐ着く", "곧 도착해요", "ya casi llego", "já estou chegando"),
    ),
    (
        ("got it", "gotcha", "roger"),
        ("明白了", "明白了", "了解", "알겠어요", "entendido", "entendi"),
    ),
    (
        ("idc", "i dont care", "i don't care", "dont care", "don't care"),
        ("我无所谓", "我無所謂", "どっちでもいい", "상관없어요", "me da igual", "tanto faz"),
    ),
    (
        ("same", "me too", "same here"),
        ("我也是", "我也是", "同じく", "저도요", "yo también", "eu também"),
    ),
    (
        ("true", "exactly", "correct", "facts", "tru"),
        ("没错", "沒錯", "その通り", "맞아요", "exacto", "exato"),
    ),
    (
        ("wrong chat", "wrong channel", "wrong window"),
        ("发错频道了", "發錯頻道了", "チャンネルを間違えた", "채널을 잘못 썼어요", "canal equivocado", "canal errado"),
    ),
    (
        ("not rdy", "not ready", "im not rdy", "im not ready", "not yet"),
        ("还没好", "還沒好", "まだ", "아직이에요", "todavía no", "ainda não"),
    ),
    (
        ("pat", "pat inc", "patrol inc", "pats inc"),
        ("巡逻怪来了", "巡邏怪來了", "巡回の敵が来る", "순찰 몹이 와요", "viene una patrulla", "patrulha chegando"),
    ),
    (
        ("adds", "add inc", "adds inc"),
        ("小怪来了", "小怪來了", "敵が増えた", "쫄이 와요", "vienen más enemigos", "mais inimigos chegando"),
    ),
    (
        ("stop",),
        ("停下", "停下", "止まって", "멈춰요", "alto", "pare"),
    ),
    (
        ("stop dps", "hold dps", "dps stop"),
        ("先停止输出", "先停止輸出", "攻撃を止めて", "공격 멈춰요", "dejen de atacar", "parem de atacar"),
    ),
    (
        ("watch out", "be careful", "careful"),
        ("小心", "小心", "気をつけて", "조심해요", "cuidado", "cuidado"),
    ),
    (
        ("follow me",),
        ("跟我来", "跟我來", "ついてきて", "따라오세요", "síganme", "me sigam"),
    ),
    (
        ("healer oom", "heals oom", "healer is oom"),
        ("治疗没蓝了", "治療沒魔了", "ヒーラーがマナ切れ", "힐러 마나가 없어요", "el sanador no tiene maná", "o curandeiro está sem mana"),
    ),
    (
        ("lom", "im lom", "low mana", "low on mana"),
        ("蓝不多了", "魔力不多了", "マナが少ない", "마나가 부족해요", "me queda poco maná", "estou com pouca mana"),
    ),
    (
        ("mana", "mana pls", "need mana", "mana break", "need to drink"),
        ("等回蓝", "等回魔", "マナ回復を待って", "마나 채울 시간 주세요", "esperen, necesito maná", "esperem, preciso de mana"),
    ),
    (
        ("drink", "drinking"),
        ("喝水回蓝", "喝水回魔", "水を飲んでマナ回復", "물 마시고 마나 채우기", "bebiendo para recuperar maná", "bebendo para recuperar mana"),
    ),
    (
        (
            "summ", "summon", "summ pls", "summon pls", "sum pls", "summon me", "summ me", "need summ",
            "need summon", "need a summon",
        ),
        ("请拉我", "請拉我", "召喚して", "소환해 주세요", "invócame, por favor", "me invoca, por favor"),
    ),
    (
        (
            "rez", "res", "rez pls", "res pls", "rez plz", "res plz", "rez me", "res me", "rez me pls", "res me pls",
            "rez me plz", "res me plz", "can u res me", "can u rez me", "need res", "need rez",
        ),
        ("请复活我", "請復活我", "蘇生して", "부활시켜 주세요", "resucítame, por favor", "me ressuscita, por favor"),
    ),
    (
        (
            "buff", "buffs", "buff pls", "buffs pls", "buff plz", "buffs plz", "buff me", "buff me pls",
            "buffs please",
        ),
        ("请加状态", "請加狀態", "バフをお願い", "버프 부탁해요", "beneficios, por favor", "buffs, por favor"),
    ),
    (
        ("heal", "heal pls", "heals pls"),
        ("请加血", "請補血", "回復をお願い", "힐 부탁해요", "cura, por favor", "cura, por favor"),
    ),
    (
        ("heal me", "heal me pls", "heal me plz"),
        ("请给我加血", "請幫我補血", "自分を回復して", "저 힐해 주세요", "cúrame, por favor", "me cura, por favor"),
    ),
    (
        ("water pls",),
        ("请给水", "請給水", "水をください", "물 좀 주세요", "agua, por favor", "água, por favor"),
    ),
    (
        ("food pls",),
        ("请给面包", "請給麵包", "食べ物をください", "음식 좀 주세요", "comida, por favor", "comida, por favor"),
    ),
    (
        ("food and water pls", "mage food pls"),
        ("请给面包和水", "請給麵包和水", "食べ物と水をください", "음식과 물 좀 주세요", "comida y agua, por favor", "comida e água, por favor"),
    ),
    (
        (
            "share", "share pls", "share quest", "share quest pls", "can u share", "can you share", "can u share?",
            "can you share?", "share?",
        ),
        ("请分享任务", "請分享任務", "クエストを共有して", "퀘스트 공유해 주세요", "comparte la misión, por favor", "compartilha a missão, por favor"),
    ),
    (
        ("bags full", "my bags are full"),
        ("包满了", "包包滿了", "バッグがいっぱい", "가방이 꽉 찼어요", "tengo las bolsas llenas", "bolsas cheias"),
    ),
    (
        ("need to repair", "need repair", "gotta repair"),
        ("我得去修装备", "我得去修裝", "装備を修理しないと", "장비 수리해야 해요", "tengo que reparar", "preciso reparar"),
    ),
    (
        ("i died", "im dead", "i'm dead"),
        ("我死了", "我死了", "死んだ", "죽었어요", "me morí", "morri"),
    ),
    (
        ("lag", "lagging", "im lagging"),
        ("卡了", "卡了", "ラグい", "렉 걸려요", "hay lag", "estou com lag"),
    ),
    (
        ("dc", "dced", "dc'd", "i dced", "sry dced", "sry dc"),
        ("掉线了", "斷線了", "回線が落ちた", "접속이 끊겼어요", "me desconecté", "caí"),
    ),
    (
        ("ding",),
        ("升级了", "升級了", "レベルアップ", "레벨 업", "subí de nivel", "subi de nível"),
    ),
    (
        ("unlucky", "sadge"),
        ("可惜", "可惜", "残念", "아쉽네요", "qué mala suerte", "que azar"),
    ),
    (
        ("oof",),
        ("哎哟", "哎喲", "うわ", "아이고", "uf", "putz"),
    ),
    (
        ("jk", "just kidding"),
        ("开玩笑的", "開玩笑的", "冗談だよ", "농담이에요", "es broma", "brincadeira"),
    ),
    (
        ("lvl?", "level?", "what lvl?", "what level?", "what lvl r u?", "what lvl are you?"),
        ("多少级？", "幾級？", "レベルは？", "몇 레벨이에요?", "¿qué nivel?", "qual nível?"),
    ),
    (
        ("what class?",),
        ("什么职业？", "什麼職業？", "クラスは？", "직업이 뭐예요?", "¿qué clase?", "qual classe?"),
    ),
    (
        ("where?", "where r u?", "where are you?", "where are u?", "where u at?"),
        ("你在哪？", "你在哪？", "どこ？", "어디예요?", "¿dónde?", "onde?"),
    ),
    (
        ("how much?",),
        ("多少？", "多少？", "いくら？", "얼마예요?", "¿cuánto?", "quanto?"),
    ),
    (
        ("u there?", "you there?"),
        ("在吗？", "在嗎？", "いる？", "거기 있어요?", "¿estás ahí?", "está aí?"),
    ),
    (
        ("why?",),
        ("为什么？", "為什麼？", "なんで？", "왜요?", "¿por qué?", "por quê?"),
    ),
    (
        ("when?",),
        ("什么时候？", "什麼時候？", "いつ？", "언제요?", "¿cuándo?", "quando?"),
    ),
    (
        ("who?",),
        ("谁？", "誰？", "誰？", "누구요?", "¿quién?", "quem?"),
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
    "tks": "thank you",
    "u": "you",
    "ur": "your",
    "tysm": "thank you so much",
    "sm": "so much",
    "grp": "group",
    "npnp": "no problem",
    "nw": "no worries",
    "srry": "sorry",
    "l8r": "see you later",
    "laters": "see you later",
    "gnight": "good night",
    "bbiab": "be back in a bit",
    "w8": "wait",
    "dunno": "I don't know",
    "ggs": "good games",
    "ggwp": "good game, well played",
    "glhf": "good luck, have fun",
    "gzz": "congratulations",
    "congratz": "congratulations",
    "lmfao": "laughing my f***ing ass off",
    "omfg": "oh my f***ing god",
    "wth": "what the hell",
    "nty": "no thank you",
    "port": "portal",
    "hbd": "happy birthday",
    "bbl": "be back later",
    "bbs": "be back soon",
    "gtg": "got to go",
    "brt": "be right there",
    "idc": "I don't care",
    "pat": "patrol",
    "pats": "patrols",
    "adds": "additional enemies",
    "dps": "damage",
    "lom": "low on mana",
    "summ": "summon",
    "sum": "summon",
    "res": "resurrect",
    "rez": "resurrect",
    "dc": "disconnected",
    "dced": "disconnected",
    "dc'd": "disconnected",
    "ding": "leveled up",
    "jk": "just kidding",
    "lvl": "level",
}


DESCRIPTIONS = {
    "\\o": ("挥手打招呼", "揮手打招呼", "手を振るあいさつ", "손을 흔드는 인사", "saludo con la mano", "aceno de saudação"),
    "o/": ("挥手打招呼", "揮手打招呼", "手を振るあいさつ", "손을 흔드는 인사", "saludo con la mano", "aceno de saudação"),
    "xd": ("大笑的表情", "大笑的表情", "大笑いの顔文字", "크게 웃는 표정", "cara de risa", "rosto rindo"),
}
SEPARATORS = ("，", "，", "、", ", ", ", ", ", ")
LISTENERS = frozenset({
    "all", "guys", "everyone", "every1", "man", "bro", "dude", "mate", "m8", "boys", "friend", "buddy",
})
NEVER_COMBINED = frozenset({
    "r", "ready", "no", "go", "gogo", "go go", "gogogo", "stop", "hold", "wait", "sec", "pat", "adds", "mana", "drink", "heal",
    "buff", "buffs", "share", "back", "true", "same", "res", "rez", "inv", "invite", "summ", "summon", "ding", "inc", "lag",
    "careful", "correct", "facts",
})
MOST_PHRASES = 3
CLOSING_MARKS = re.compile(r"[\s!.]+$")
QUESTION_MARKS = re.compile(r"\s*\?[\s?!.]*$")
EMOTICONS = re.compile(r"(?:\s+xd+|\s*(?:[:;=]-?[)(dp3/o]|<3|\^\^)|[\s!.,~]+)+$")
PAUSES = re.compile(r"[,!.]+")
DRAWN_OUT_LETTER = re.compile(r"([a-z])\1{2,}")


def lookup(text: str, target: TargetLanguage = TargetLanguage.ZH_HANS) -> TranslationResult | None:
    phrases = _phrases(" ".join(text.lower().split()))
    if not phrases:
        return None
    column = COLUMN[target]
    meanings = dict.fromkeys(TRANSLATIONS[phrase][column] for phrase in phrases)
    return TranslationResult(SEPARATORS[column].join(meanings), explain(" ".join(phrases), target))


def _phrases(message: str) -> tuple[str, ...]:
    whole = QUESTION_MARKS.sub("?", message) if "?" in message else CLOSING_MARKS.sub("", message)
    plain = EMOTICONS.sub("", message)
    for form in (whole, _shortened(whole), plain, _shortened(plain)):
        if form in TRANSLATIONS:
            return (form,)
    if "?" in message:
        return ()
    return _combined(plain) or _combined(_shortened(plain))


def _shortened(form: str) -> str:
    return DRAWN_OUT_LETTER.sub(r"\1", form)


def _combined(message: str) -> tuple[str, ...]:
    words = PAUSES.sub(" ", message).split()
    if " ".join(words) in TRANSLATIONS:
        return (" ".join(words),)
    if words and words[-1] in LISTENERS:
        words.pop()
    phrases: list[str] = []
    while words:
        length = next((length for length in range(len(words), 0, -1) if _combines(" ".join(words[:length]))), 0)
        if not length:
            return ()
        phrases.append(" ".join(words[:length]))
        del words[:length]
    return tuple(phrases) if len({TRANSLATIONS[phrase] for phrase in phrases}) <= MOST_PHRASES else ()


def _combines(phrase: str) -> bool:
    return phrase in TRANSLATIONS and phrase not in NEVER_COMBINED


def explain(form: str, target: TargetLanguage = TargetLanguage.ZH_HANS) -> str | None:
    column = COLUMN[target]
    explained = []
    for part in dict.fromkeys(part.removesuffix("?") for part in form.split(" ")):
        if part in EXPANSIONS:
            explained.append(f"{part} = {EXPANSIONS[part]}")
        elif part in DESCRIPTIONS:
            explained.append(f"{part} = {DESCRIPTIONS[part][column]}")
    return SEPARATORS[column].join(explained) or None
