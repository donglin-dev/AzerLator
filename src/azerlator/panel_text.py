import re

from azerlator.interface_text import Text, catalog

WINDOW_TITLE = Text("AzerLator", "AzerLator", "AzerLator", "AzerLator")
BACKDROP_TITLE = Text("AzerLator 底色", "AzerLator 底色", "AzerLator 背景", "AzerLator backdrop")
LIVE_TEXT_TITLE = Text("AzerLator 译文", "AzerLator 譯文", "AzerLator 訳文", "AzerLator text")
HEADER_TITLE = Text("AzerLator 页签", "AzerLator 頁籤", "AzerLator タブ", "AzerLator tabs")
GRIP_TITLE = Text("AzerLator 调整大小", "AzerLator 調整大小", "AzerLator サイズ変更", "AzerLator resize")
BACKDROP_MENU_TITLE = Text(
    "AzerLator 文字暗底", "AzerLator 文字暗底", "AzerLator 文字の背景", "AzerLator text backdrop",
)
TEXT_SIZE_MENU_TITLE = Text("AzerLator 字号", "AzerLator 字型大小", "AzerLator 文字サイズ", "AzerLator text size")
CHANNEL_MENU_TITLE = Text("AzerLator 频道", "AzerLator 頻道", "AzerLator チャンネル", "AzerLator channels")

VIEW_LIVE = Text("实时翻译", "即時翻譯", "リアルタイム翻訳", "Live")
VIEW_REPLY = Text("写英文回复", "寫英文回覆", "英語で返信", "Reply")
VIEW_SETTINGS = Text("设置", "設定", "設定", "Settings")

CHANNEL_BUTTON = Text("频道 ▾", "頻道 ▾", "チャンネル ▾", "Channels ▾")
CHANNEL_BUTTON_COMPACT = Text("频道", "頻道", "チャンネル", "Channels")
LIVE_RUNNING = Text("翻译中", "翻譯中", "翻訳中", "On")
LIVE_PAUSED = Text("已暂停", "已暫停", "停止中", "Paused")

CHANNEL_SAY = Text("附近", "說", "発言", "Say")
CHANNEL_YELL = Text("喊话", "大喊", "叫ぶ", "Yell")
CHANNEL_PARTY = Text("小队", "隊伍", "パーティー", "Party")
CHANNEL_RAID = Text("团队", "團隊", "レイド", "Raid")
CHANNEL_INSTANCE = Text("副本", "副本", "インスタンス", "Instance")
CHANNEL_WHISPER = Text("密语", "悄悄話", "ウィスパー", "Whisper")
CHANNEL_GENERAL = Text("区域综合", "綜合", "一般", "General")
CHANNEL_TRADE = Text("交易", "交易", "トレード", "Trade")
CHANNEL_GUILD = Text("公会", "公會", "ギルド", "Guild")
CHANNEL_OFFICER = Text("公会官员", "公會幹部", "オフィサー", "Officer")
CHANNEL_RAID_WARNING = Text("团队警报", "團隊警告", "レイド警告", "Raid Warning")
CHANNEL_CHANNEL = Text("频道", "頻道", "チャンネル", "Channel")
CHANNEL_EMOTE = Text("自定义表情", "自訂表情", "エモート", "Emote")
CHANNEL_BNET_WHISPER = Text("战网密语", "Battle.net 悄悄話", "Battle.net ウィスパー", "Battle.net Whisper")
CHANNEL_COMMUNITY = Text("社区", "社群", "コミュニティ", "Community")

RETRY = Text("重试", "重試", "再試行", "Retry")
PAUSED_STATUS = Text("翻译已暂停 · {}", "翻譯已暫停 · {}", "翻訳を停止しました · {}", "Translation paused · {}")
LOADING_MODELS = Text(
    "正在查询可用模型…", "正在查詢可用模型…", "利用できるモデルを確認しています…", "Loading available models…",
)
TRANSLATING_DRAFT = Text("正在翻译草稿…", "正在翻譯草稿…", "下書きを翻訳しています…", "Translating your draft…")
OPEN_SERVICE = Text("在主窗口设置", "在主視窗設定", "メインウィンドウで設定", "Set up in main window")
CHOOSE_SERVICE = Text(
    "请在 AzerLator 主窗口选择翻译服务。",
    "請在 AzerLator 主視窗選擇翻譯服務。",
    "AzerLator のメインウィンドウで翻訳サービスを選んでください。",
    "Choose a translation service in the AzerLator main window.",
)
CHOOSE_MODEL = Text(
    "请在 AzerLator 主窗口的「翻译服务」一栏选择模型。",
    "請在 AzerLator 主視窗的「翻譯服務」一欄選擇模型。",
    "AzerLator のメインウィンドウの「翻訳サービス」でモデルを選んでください。",
    "Choose a model under “Translation service” in the AzerLator main window.",
)
TYPED_MODEL_NOTE = Text(
    "此接口不提供模型列表，请在 AzerLator 主窗口的「翻译服务」一栏填写模型名。",
    "此介面不提供模型清單，請在 AzerLator 主視窗的「翻譯服務」一欄填寫模型名稱。",
    "このエンドポイントはモデル一覧を提供していません。AzerLator のメインウィンドウの「翻訳サービス」でモデル名を入力してください。",
    "This endpoint does not list its models. Type a model name under “Translation service” in the AzerLator "
    "main window.",
)
SERVICE_NOT_CONNECTED = Text(
    "还没有连上翻译服务。", "還沒有連上翻譯服務。", "翻訳サービスにまだ接続できていません。",
    "Not connected to the translation service yet.",
)
UNEXPECTED_ERROR = Text(
    "发生错误，已记入日志", "發生錯誤，已記入日誌", "エラーが発生しました。ログに記録しました",
    "Something went wrong. Details are in the log",
)
LEGACY_NOTE = Text(
    "游戏里的色块是旧版本，请在 AzerLator 的窗口里更新色块",
    "遊戲裡的色塊是舊版本，請在 AzerLator 的視窗裡更新色塊",
    "ゲーム内のカラーブロックが古いバージョンです。AzerLator のウィンドウで更新してください",
    "The color block in the game is an old version. Update it in the AzerLator window",
)
NEWER_NOTE = Text(
    "游戏里的色块比这个程序新，请运行新版的 AzerLator 安装程序",
    "遊戲裡的色塊比這個程式新，請執行新版的 AzerLator 安裝程式",
    "ゲーム内のカラーブロックがこのプログラムより新しいバージョンです。新しい AzerLator のインストーラーを実行してください",
    "The color block in the game is newer than this program. Run the latest AzerLator installer",
)

SETTINGS_UNREADABLE = Text(
    "无法读取本地设置。", "無法讀取本機設定。", "保存された設定を読み込めません。", "Could not read the saved settings.",
)
SETTINGS_UNSAVED = Text(
    "无法保存本地设置。", "無法儲存本機設定。", "設定を保存できません。", "Could not save the settings.",
)
KEY_UNREADABLE = Text(
    "无法读取本地 API Key，请重新配置。",
    "無法讀取本機的 API Key，請重新設定。",
    "保存された APIキーを読み込めません。もう一度設定してください。",
    "Could not read the saved API key. Enter it again.",
)
KEY_UNSAVED = Text(
    "无法保存本地 API Key。", "無法儲存 API Key。", "APIキーを保存できません。", "Could not save the API key.",
)
NO_MODEL_FOR_KEY = Text(
    "此密钥没有可用的翻译模型。",
    "此金鑰沒有可用的翻譯模型。",
    "この APIキーで使える翻訳モデルがありません。",
    "This API key has no translation model available.",
)
SAVED_MODEL_MISSING = Text(
    "已保存的模型对当前密钥不可用，请重新选择。",
    "已儲存的模型無法用於目前的金鑰，請重新選擇。",
    "保存されているモデルは現在の APIキーでは使えません。選び直してください。",
    "The saved model is not available for this API key. Choose another one.",
)
BASE_URL_NEEDS_KEY = Text(
    "更换接口地址时，请同时填入该接口的 API Key。",
    "更換介面位址時，請同時填入該介面的 API Key。",
    "エンドポイントを変更するときは、そのエンドポイントの APIキーも入力してください。",
    "When you change the endpoint, also enter the API key for that endpoint.",
)

MESSAGE_PREFIX = Text("[{}] {}：", "[{}] {}：", "[{}] {}：", "[{}] {}: ")
BATTLE_NET_FRIEND = Text("战网好友", "Battle.net 好友", "Battle.net フレンド", "Battle.net friend")
WHISPER_TO = Text("发给 {}", "發給 {}", "{} 宛", "To {}")
WAITING_TRANSLATION = Text("翻译中…", "翻譯中…", "翻訳中…", "Translating…")

DRAFT_HEADING = Text("草稿", "草稿", "下書き", "Draft")
PREVIEW_BUTTON = Text("预览英文", "預覽英文", "英語をプレビュー", "Preview English")
PREVIEW_HEADING = Text("英文预览", "英文預覽", "英語のプレビュー", "English preview")
PREVIOUS_PREVIEW_HEADING = Text("上次英文译文", "上次的英文譯文", "前回の英訳", "Previous English text")
COPIED_HEADING = Text("已复制英文", "已複製英文", "英語をコピーしました", "English copied")
PREVIOUS_COPIED_HEADING = Text(
    "已复制上次译文", "已複製上次的譯文", "前回の英訳をコピーしました", "Previous text copied",
)
COPY_BUTTON = Text("复制英文", "複製英文", "英語をコピー", "Copy English")
VOICE_NOTE = Text(
    "语音输入：点一下草稿框，再按 Win + H",
    "語音輸入：點一下草稿框，再按 Win + H",
    "音声入力：下書き欄をクリックして Win + H",
    "Voice typing: click the draft box, then press Win + H",
)
GAME_CHAT_SWITCH_LABEL = Text(
    "自动操作游戏聊天框", "自動操作遊戲聊天框", "ゲームのチャット欄を自動で操作する", "Operate the game chat box automatically",
)
COPY_AND_PASTE_NOTE = Text(
    "复制并粘贴到游戏聊天框，按回车发送",
    "複製並貼到遊戲聊天框，按 Enter 送出",
    "コピーしてゲームのチャット欄に貼り付けます。Enter で送信",
    "Copies and pastes into the game chat box. Press Enter to send",
)
COPY_ONLY_NOTE = Text(
    "复制后到游戏聊天框粘贴",
    "複製後到遊戲聊天框貼上",
    "コピー後、ゲームのチャット欄に貼り付けてください",
    "After copying, paste it into the game chat box",
)
GAME_CHAT_SWITCH_NOTE = Text(
    "开启后，点「复制英文」会切回游戏、打开聊天框并粘贴英文；在实时翻译里点名字或频道，会打开对应的游戏聊天框。"
    "两处都不会替你发送。这是模拟按键，可能属于暴雪不允许的自动操作，有一定风险。",
    "開啟後，點「複製英文」會切回遊戲、打開聊天框並貼上英文；在即時翻譯裡點名字或頻道，會打開對應的遊戲聊天框。"
    "兩處都不會替你送出。這是模擬按鍵，可能屬於暴雪不允許的自動操作，有一定風險。",
    "オンにすると、「英語をコピー」を押したときにゲームへ戻り、チャット欄を開いて英語を貼り付けます。"
    "リアルタイム翻訳で名前やチャンネルをクリックすると、対応するゲームのチャット欄を開きます。どちらもメッセージは送信しません。"
    "キー入力を自動で送る仕組みのため、Blizzard が認めていない自動操作にあたる可能性があり、リスクがあります。",
    "When this is on, clicking “Copy English” switches back to the game, opens the chat box and pastes the "
    "English text, and clicking a name or channel in the live translation opens the matching game chat box. "
    "Neither sends a message for you. This works by simulating key presses, which Blizzard may treat as "
    "prohibited automation, so use it at your own risk.",
)

PASTE_PASTED = Text(
    "已粘贴到游戏聊天框，按回车发送",
    "已貼到遊戲聊天框，按 Enter 送出",
    "ゲームのチャット欄に貼り付けました。Enter で送信",
    "Pasted into the game chat box. Press Enter to send",
)
PASTE_TOO_LONG = Text(
    "英文超过 {} 个字符，游戏会截断，请删短后再复制",
    "英文超過 {} 個字元，遊戲會截斷，請刪短後再複製",
    "英語が {} 文字を超えています。ゲーム側で切り捨てられるため、短くしてからコピーしてください",
    "The English text is over {} characters and the game would cut it off. Shorten it and copy again",
)
PASTE_NO_GAME_WINDOW = Text(
    "已复制英文，未找到游戏窗口",
    "已複製英文，找不到遊戲視窗",
    "英語をコピーしました。ゲームのウィンドウが見つかりません",
    "English copied. The game window was not found",
)
PASTE_FOREGROUND_FAILED = Text(
    "已复制英文，请切回游戏后按回车、Ctrl+V",
    "已複製英文，請切回遊戲後按 Enter、Ctrl+V",
    "英語をコピーしました。ゲームに戻って Enter、Ctrl+V を押してください",
    "English copied. Switch back to the game, then press Enter and Ctrl+V",
)
PASTE_AUTO_PASTE_OFF = Text(
    "已复制英文，请回到游戏按回车后 Ctrl+V 粘贴",
    "已複製英文，請回到遊戲按 Enter 後用 Ctrl+V 貼上",
    "英語をコピーしました。ゲームに戻り、Enter を押してから Ctrl+V で貼り付けてください",
    "English copied. Go back to the game, press Enter, then paste with Ctrl+V",
)
PASTE_CHAT_HAS_TEXT = Text(
    "游戏聊天框里已有文字，英文已复制，可按 Ctrl+V 粘贴",
    "遊戲聊天框裡已有文字，英文已複製，可按 Ctrl+V 貼上",
    "ゲームのチャット欄に入力中の文字があります。英語はコピー済みです。Ctrl+V で貼り付けられます",
    "The game chat box already has text. English copied; paste it with Ctrl+V",
)
PASTE_OTHER_INPUT = Text(
    "游戏里有其他输入框在输入，英文已复制",
    "遊戲裡有其他輸入框正在輸入，英文已複製",
    "ゲーム内の別の入力欄が使用中です。英語はコピー済みです",
    "Another input box is active in the game. English copied",
)
PASTE_STATE_UNKNOWN = Text(
    "已复制英文，请按回车后 Ctrl+V 粘贴",
    "已複製英文，請按 Enter 後用 Ctrl+V 貼上",
    "英語をコピーしました。Enter を押してから Ctrl+V で貼り付けてください",
    "English copied. Press Enter, then paste with Ctrl+V",
)
PASTE_CHAT_NOT_OPENED = Text(
    "未能打开聊天框，请手动按回车后 Ctrl+V",
    "無法打開聊天框，請手動按 Enter 後 Ctrl+V",
    "チャット欄を開けませんでした。Enter を押してから Ctrl+V を押してください",
    "Could not open the chat box. Press Enter yourself, then Ctrl+V",
)

OPEN_SWITCH_OFF = Text(
    "在「写英文回复」页打开「自动操作游戏聊天框」后，点名字或频道可以打开游戏聊天框",
    "在「寫英文回覆」頁打開「自動操作遊戲聊天框」後，點名字或頻道可以打開遊戲聊天框",
    "「英語で返信」ページで「ゲームのチャット欄を自動で操作する」をオンにすると、名前やチャンネルのクリックでゲームのチャット欄を開けます",
    "Turn on “Operate the game chat box automatically” on the “Reply” page to open the game chat box by clicking "
    "a name or channel",
)
OPEN_NO_ORIGIN = Text(
    "这一行不能打开游戏聊天框",
    "這一行不能打開遊戲聊天框",
    "この行からはゲームのチャット欄を開けません",
    "This line cannot open the game chat box",
)
OPEN_ADDON_TOO_OLD = Text(
    "游戏里的色块版本较旧，请在主窗口更新色块后再点名字",
    "遊戲裡的色塊版本較舊，請在主視窗更新色塊後再點名字",
    "ゲーム内のカラーブロックのバージョンが古いため、メインウィンドウで更新してからクリックしてください",
    "The color block in the game is an older version. Update it in the main window, then click again",
)
OPEN_NO_GAME_WINDOW = Text(
    "未找到游戏窗口", "找不到遊戲視窗", "ゲームのウィンドウが見つかりません", "The game window was not found",
)
OPEN_FOREGROUND_FAILED = Text(
    "没能切回游戏，请在游戏里自己打开聊天框",
    "無法切回遊戲，請在遊戲裡自己打開聊天框",
    "ゲームに戻れませんでした。ゲーム内で自分でチャット欄を開いてください",
    "Could not switch back to the game. Open the chat box in the game yourself",
)
OPEN_KEYS_HELD = Text(
    "键盘上有按键没有松开，请松开后再点",
    "鍵盤上有按鍵沒有放開，請放開後再點",
    "キーが押されたままです。キーを離してからもう一度クリックしてください",
    "A key is being held down. Release it, then click again",
)
OPEN_OTHER_INPUT = Text(
    "游戏里有其他输入框在输入，没有打开聊天框",
    "遊戲裡有其他輸入框正在輸入，沒有打開聊天框",
    "ゲーム内の別の入力欄が使用中のため、チャット欄は開いていません",
    "Another input box is active in the game. The chat box was not opened",
)
OPEN_STATE_UNKNOWN = Text(
    "读不到游戏聊天框的状态，没有打开聊天框",
    "讀不到遊戲聊天框的狀態，沒有打開聊天框",
    "ゲームのチャット欄の状態を読み取れないため、チャット欄は開いていません",
    "Could not read the state of the game chat box, so it was not opened",
)
OPEN_CHAT_NOT_CLEARED = Text(
    "没能清空游戏聊天框，请按 Esc 后再点",
    "無法清空遊戲聊天框，請按 Esc 後再點",
    "ゲームのチャット欄を空にできませんでした。Esc を押してからもう一度クリックしてください",
    "Could not clear the game chat box. Press Esc, then click again",
)
OPEN_CHAT_NOT_OPENED = Text(
    "没能打开游戏聊天框", "無法打開遊戲聊天框", "ゲームのチャット欄を開けませんでした",
    "Could not open the game chat box",
)
OPEN_CLIPBOARD_FAILED = Text(
    "剪贴板被其他程序占用，没有打开聊天框",
    "剪貼簿被其他程式占用，沒有打開聊天框",
    "クリップボードがほかのプログラムに使われているため、チャット欄は開いていません",
    "Another program is using the clipboard. The chat box was not opened",
)
OPEN_PASTE_NOT_SEEN = Text(
    "没能把命令粘贴进游戏聊天框，剪贴板里原来的内容没有放回。请等游戏恢复后再重新复制",
    "無法把指令貼進遊戲聊天框，剪貼簿裡原來的內容沒有放回。請等遊戲恢復後再重新複製",
    "コマンドをゲームのチャット欄に貼り付けられませんでした。クリップボードの元の内容は戻していません。"
    "コピーし直すのは、ゲームが復帰してからにしてください",
    "Could not paste the command into the game chat box. The old clipboard content was not put back. "
    "Wait until the game responds before you copy it again",
)

LIVE_HEADING = Text("实时翻译", "即時翻譯", "リアルタイム翻訳", "Live translation")
LIVE_SWITCH = Text("开启", "開啟", "オン", "On")
PRIVACY_NOTE = Text(
    "聊天正文和同频道前文会发送给 {}。",
    "聊天內容和同頻道先前的訊息會傳送給 {}。",
    "チャットの本文と同じチャンネルの直前の発言が {} に送信されます。",
    "Chat messages and earlier messages from the same channel are sent to {}.",
)
SHOW_ORIGINAL = Text("显示原文", "顯示原文", "原文を表示", "Show original text")
BROWSER_PRIVACY_NOTE = Text(
    "聊天正文会发送给{}，对方可能保存这些文字。",
    "聊天內容會傳送給{}，對方可能保存這些文字。",
    "チャットの本文は {} に送信され、保存される可能性があります。",
    "Chat messages are sent to {}, which may keep the text.",
)
PRIVACY_BY_CHANNEL = Text(
    "按频道分别发送：", "依頻道分別傳送：", "チャンネルごとに送信先が異なります：", "Sent by channel:",
)
EXPLANATION_UNSUPPORTED = Text(
    "微软和谷歌翻译不支持术语解释",
    "微軟和 Google 翻譯不支援術語解釋",
    "Microsoft 翻訳と Google 翻訳は用語の説明に対応していません",
    "Microsoft and Google do not support term explanations",
)
SHOW_EXPLANATION = Text("显示术语解释", "顯示術語解釋", "用語の説明を表示", "Show term explanations")
TRANSLATE_WHISPERS = Text(
    "翻译角色和战网密语（仅本次启动）",
    "翻譯角色和 Battle.net 悄悄話（僅本次啟動）",
    "キャラクターと Battle.net のウィスパーを翻訳（今回の起動のみ）",
    "Translate character and Battle.net whispers (this run only)",
)
CHANNEL_NOTE = Text(
    "翻译哪些频道，在标题栏的「频道」里随时勾选。",
    "要翻譯哪些頻道，可隨時在標題列的「頻道」裡勾選。",
    "翻訳するチャンネルは、タイトルバーの「チャンネル」でいつでも選べます。",
    "Pick the channels to translate at any time under “Channels” in the title bar.",
)
BACKDROP_LABEL = Text("文字暗底", "文字暗底", "文字の背景", "Text backdrop")
BACKDROP_NOTE = Text(
    "在实时翻译的文字后面垫一层半透明黑底，游戏画面较亮时文字更容易看清。",
    "在即時翻譯的文字後面墊一層半透明黑底，遊戲畫面較亮時文字更容易看清。",
    "リアルタイム翻訳の文字の後ろに半透明の黒い背景を敷きます。ゲーム画面が明るいときに文字が読みやすくなります。",
    "Puts a translucent black layer behind the live translation so the text is easier to read on bright scenes.",
)
BACKDROP_OFF = Text("关闭", "關閉", "オフ", "Off")
BACKDROP_DEFAULT_LEVEL = Text("{:.2f}（默认）", "{:.2f}（預設）", "{:.2f}（既定）", "{:.2f} (default)")
TEXT_SIZE_LABEL = Text("字号", "字型大小", "文字サイズ", "Text size")
TEXT_SIZE_STANDARD = Text("标准", "標準", "標準", "Standard")
TEXT_SIZE_LARGE = Text("大", "大", "大", "Large")
TEXT_SIZE_NOTE = Text(
    "「大」放大频道、名字和译文，原文和术语解释保持原来的大小。",
    "「大」會放大頻道、名字和譯文，原文和術語解釋維持原來的大小。",
    "「大」にすると、チャンネル、名前、訳文が大きくなります。原文と用語の説明の大きさは変わりません。",
    "“Large” enlarges the channel, name and translation. The original text and term explanations keep their size.",
)
CLEAR_BUTTON = Text(
    "清空实时翻译记录", "清空即時翻譯記錄", "リアルタイム翻訳の記録を消去", "Clear live translations",
)
CLEAR_NOTE = Text(
    "清空所有聊天页签已显示的译文，无法恢复",
    "清空所有聊天頁籤已顯示的譯文，無法復原",
    "すべてのチャットタブに表示された訳文を消去します。元に戻せません",
    "Removes the translations shown for every chat tab. This cannot be undone",
)
CLEARED_NOTICE = Text(
    "实时翻译记录已清空", "即時翻譯記錄已清空", "リアルタイム翻訳の記録を消去しました", "Live translations cleared",
)

MORE_HEADING = Text("更多设置", "更多設定", "その他の設定", "More settings")
MORE_LABEL = Text(
    "翻译服务 · token 用量 · 翻译风格",
    "翻譯服務 · token 用量 · 翻譯風格",
    "翻訳サービス · トークン使用量 · 翻訳スタイル",
    "Translation service · Token usage · Translation style",
)
OPEN_MAIN_WINDOW = Text("打开主窗口", "打開主視窗", "メインウィンドウを開く", "Open main window")

BLOCK_HEADING = Text("游戏内色块", "遊戲內色塊", "ゲーム内のカラーブロック", "Color block in the game")
BLOCK_NOTES = Text(
    (
        "色块是游戏画面角落的一小条彩色方格，小窗靠它读取聊天。请不要用其他窗口挡住它。",
        "开启：在角色选择界面点「插件」，勾选 AzerLator，进入游戏后色块自动出现。",
        "关闭：取消勾选后重新进入游戏或重载界面，色块消失。",
    ),
    (
        "色塊是遊戲畫面角落的一小條彩色方格，小視窗靠它讀取聊天。請不要用其他視窗擋住它。",
        "開啟：在角色選擇畫面點「插件」，勾選 AzerLator，進入遊戲後色塊會自動出現。",
        "關閉：取消勾選後重新進入遊戲或重新載入介面，色塊消失。",
    ),
    (
        "カラーブロックは、ゲーム画面の隅に表示される小さな色付きマスの列です。オーバーレイはここからチャットを読み取ります。ほかのウィンドウで隠さないでください。",
        "オンにする：キャラクター選択画面で「AddOns」を押し、AzerLator にチェックを入れます。ゲームに入るとカラーブロックが表示されます。",
        "オフにする：チェックを外してからゲームに入り直すか、UI を再読み込みすると、カラーブロックが消えます。",
    ),
    (
        ("The color block is a small strip of colored squares in a corner of the game screen. The overlay reads "
         "chat from it, so do not cover it with other windows."),
        ("To turn it on: click AddOns on the character selection screen and tick AzerLator. The color block "
         "appears once you enter the game."),
        "To turn it off: untick it, then re-enter the game or reload the UI. The color block disappears.",
    ),
)
YIELD_LABEL = Text(
    "游戏窗口盖住小窗时隐藏小窗",
    "遊戲視窗蓋住小視窗時隱藏小視窗",
    "ゲームのウィンドウと重なったらオーバーレイを隠す",
    "Hide the overlay when a game window covers it",
)
YIELD_NOTE = Text(
    "商人、仓库、地图等游戏窗口和小窗重叠时，小窗暂时隐藏，关闭这些窗口后恢复。",
    "商人、銀行、地圖等遊戲視窗和小視窗重疊時，小視窗會暫時隱藏，關閉這些視窗後恢復。",
    "商人、銀行、マップなどのゲームのウィンドウとオーバーレイが重なると、オーバーレイを一時的に隠します。"
    "それらのウィンドウを閉じると元に戻ります。",
    "When a game window such as a vendor, the bank or the map overlaps the overlay, the overlay hides for a "
    "while and comes back after you close that window.",
)

VERSION_HEADING = Text("版本", "版本", "バージョン", "Version")
PROGRAM_VERSION_LINE = Text("AzerLator {}", "AzerLator {}", "AzerLator {}", "AzerLator {}")
ADDON_VERSION_LINE = Text(
    "游戏里的色块 {}", "遊戲裡的色塊 {}", "ゲーム内のカラーブロック {}", "Color block in the game {}",
)
ADDON_NOT_SEEN = Text("未检测到", "未偵測到", "未検出", "not detected")
ADDON_UNKNOWN = Text("版本未知", "版本不明", "バージョン不明", "unknown version")
ADDON_LEGACY = Text("旧版本", "舊版本", "古いバージョン", "old version")
ADDON_NEWER = Text("比这个程序新", "比這個程式新", "このプログラムより新しい", "newer than this program")

CHANNEL_MENU_HEADING = Text("翻译频道", "翻譯頻道", "翻訳するチャンネル", "Channels to translate")
CHANNEL_MENU_WHISPERS = Text(
    "角色和战网密语（仅本次启动）",
    "角色和 Battle.net 悄悄話（僅本次啟動）",
    "キャラクターと Battle.net のウィスパー（今回の起動のみ）",
    "Character and Battle.net whispers (this run only)",
)
CHANNEL_MENU_NOTE = Text("勾选后立即生效", "勾選後立即生效", "選ぶとすぐに反映されます", "Changes apply right away")

LIMIT_REACHED_STATUS = Text(
    "今天的用量已达到每日上限，实时翻译已暂停，明天自动恢复。可在主窗口的「token 用量」一栏调高上限。",
    "今天的用量已達到每日上限，即時翻譯已暫停，明天自動恢復。可在主視窗的「token 用量」一欄調高上限。",
    "今日の使用量が1日の上限に達したため、リアルタイム翻訳を停止しました。明日、自動で再開します。"
    "上限はメインウィンドウの「トークン使用量」で引き上げられます。",
    "Today’s usage has reached the daily limit, so live translation is paused and resumes tomorrow. You can "
    "raise the limit under “Token usage” in the main window.",
)
ONE_CHANNEL = Text("{}频道", "{}頻道", "「{}」チャンネル", "the {} channel")
ITS_CHANNELS = Text("用它翻译的频道", "用它翻譯的頻道", "このサービスを使うチャンネル", "the channels that use it")
PART_REFUSED = Text(
    "{}拒绝了请求，{}已暂停。",
    "{}拒絕了請求，{}已暫停。",
    "{} にリクエストを拒否されたため、{}の翻訳を停止しました。",
    "{} refused the request, so translation of {} is paused.",
)
PART_CHANGED = Text(
    "{}的接口可能变了，{}已暂停。",
    "{}的介面可能變了，{}已暫停。",
    "{} の仕様が変わった可能性があるため、{}の翻訳を停止しました。",
    "{} may have changed, so translation of {} is paused.",
)
PART_OTHER = Text("{}{}已暂停。", "{}{}已暫停。", "{}{}の翻訳を停止しました。", "{} Translation of {} is paused.")
PART_LIMIT = Text(
    "{} 今天的用量已达到每日上限，{}已暂停，明天自动恢复。",
    "{} 今天的用量已達到每日上限，{}已暫停，明天自動恢復。",
    "{} の今日の使用量が1日の上限に達したため、{}の翻訳を停止しました。明日、自動で再開します。",
    "Today’s {} usage has reached the daily limit, so translation of {} is paused until tomorrow.",
)
SENTENCE_END = Text("。", "。", "。", ".")
NOTICE_COUNT = Text("（{}/{}）", "（{}/{}）", "（{}/{}）", " ({}/{})")
DISMISS = Text("×", "×", "×", "×")
OPEN_USAGE = Text("在主窗口调整", "在主視窗調整", "メインウィンドウで変更", "Adjust in main window")

text = catalog(globals())

def channel_label(channel: str) -> str:
    return getattr(text, "CHANNEL_" + channel.upper())


def sender_label(sender: str) -> str:
    return re.sub(r"\|K[^|]*\|k", text.BATTLE_NET_FRIEND, sender)
