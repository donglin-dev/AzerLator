from azerlator.interface_text import Text, catalog

TITLE = Text("AzerLator", "AzerLator", "AzerLator", "AzerLator")
SUBTITLE = Text(
    "魔兽世界聊天实时翻译", "魔獸世界聊天即時翻譯", "World of Warcraft チャットのリアルタイム翻訳",
    "Live chat translation for World of Warcraft",
)
BLOCK_HEADING = Text("游戏里的色块", "遊戲裡的色塊", "ゲーム内のカラーブロック", "Color block in the game")
BLOCK_INTRO = Text(
    "色块是游戏画面角落的一小条彩色方格，小窗靠它读取聊天。装好后进入游戏，色块会自动出现。"
    "没有出现时，请在角色选择界面点「插件」，勾选 AzerLator。",
    "色塊是遊戲畫面角落的一小條彩色方格，小視窗靠它讀取聊天。裝好後進入遊戲，色塊會自動出現。"
    "沒有出現時，請在角色選擇畫面點「插件」，勾選 AzerLator。",
    "カラーブロックは、ゲーム画面の隅に表示される小さな色付きマスの列です。オーバーレイはここからチャットを読み取ります。"
    "インストール後にゲームへ入ると自動で表示されます。"
    "表示されないときは、キャラクター選択画面で「AddOns」を押し、AzerLator にチェックを入れてください。",
    "The color block is a small strip of colored squares in a corner of the game screen. The overlay reads chat "
    "from it. Once installed, it appears by itself when you enter the game. If it does not, click AddOns on "
    "the character selection screen and tick AzerLator.",
)
AUTOSTART_LABEL = Text(
    "开机时自动启动 AzerLator", "開機時自動啟動 AzerLator", "Windows の起動時に AzerLator を自動で起動する",
    "Start AzerLator when Windows starts",
)
AUTOSTART_NOTE = Text(
    "开启后，开机时只显示托盘图标，不打开这个窗口。",
    "開啟後，開機時只顯示系統匣圖示，不會打開這個視窗。",
    "オンにすると、起動時は通知領域のアイコンだけが表示され、このウィンドウは開きません。",
    "When this is on, only the tray icon appears at startup and this window stays closed.",
)
AUTOSTART_SOURCE_NOTE = Text(
    "从源码运行时不能开启，只有安装版可以。",
    "從原始碼執行時無法開啟，只有安裝版可以。",
    "ソースコードから実行しているときはオンにできません。インストール版でのみ使えます。",
    "Not available when running from source. Only the installed version can turn this on.",
)
AUTOSTART_FAILED_NOTE = Text(
    "没能修改开机启动项。", "無法修改開機啟動項目。", "スタートアップの設定を変更できませんでした。",
    "Could not change the startup entry.",
)
OPEN_LOGS = Text("打开日志文件夹", "打開日誌資料夾", "ログフォルダーを開く", "Open log folder")
QUIT = Text("退出 AzerLator", "結束 AzerLator", "AzerLator を終了", "Quit AzerLator")
QUIT_NOTE = Text(
    "退出后小窗不再出现，游戏里的色块仍会显示。要关掉色块，请在游戏的插件列表里取消勾选 AzerLator，"
    "然后在聊天框输入 /reload。",
    "結束後小視窗不再出現，遊戲裡的色塊仍會顯示。要關掉色塊，請在遊戲的插件清單裡取消勾選 AzerLator，"
    "然後在聊天框輸入 /reload。",
    "終了するとオーバーレイは表示されなくなりますが、ゲーム内のカラーブロックは表示されたままです。"
    "カラーブロックを消すには、ゲームのアドオン一覧で AzerLator のチェックを外し、チャット欄に /reload と入力してください。",
    "After you quit, the overlay no longer appears, but the color block stays in the game. To remove the color "
    "block, untick AzerLator in the game’s AddOns list, then type /reload in the chat box.",
)
CHOOSE_DIALOG_TITLE = Text(
    "选择魔兽世界的安装文件夹", "選擇魔獸世界的安裝資料夾", "World of Warcraft のインストールフォルダーを選択",
    "Choose the World of Warcraft installation folder",
)
GAME_DIRECTORY_LABEL = Text("游戏目录", "遊戲目錄", "ゲームフォルダー", "Game folder")

SEARCHING_TEXT = Text(
    "正在寻找游戏目录…", "正在尋找遊戲目錄…", "ゲームフォルダーを探しています…", "Looking for the game folder…",
)
NOT_FOUND_TEXT = Text("没有找到", "沒有找到", "見つかりません", "Not found")
CHANGE_DIRECTORY = Text("更改…", "更改…", "変更…", "Change…")
CHOOSE_DIRECTORY = Text("选择游戏目录…", "選擇遊戲目錄…", "ゲームフォルダーを選択…", "Choose game folder…")
REINSTALL = Text("重新安装", "重新安裝", "再インストール", "Reinstall")
UPDATE_BLOCK = Text("更新色块", "更新色塊", "カラーブロックを更新", "Update color block")
INSTALL_BLOCK = Text("安装色块", "安裝色塊", "カラーブロックをインストール", "Install color block")
OPEN_BLOCK_FOLDER = Text(
    "打开色块文件夹", "打開色塊資料夾", "カラーブロックのフォルダーを開く", "Open color block folder",
)
OPEN_ADDONS_FOLDER = Text(
    "打开游戏的 AddOns 文件夹", "打開遊戲的 AddOns 資料夾", "ゲームの AddOns フォルダーを開く",
    "Open the game’s AddOns folder",
)
RECHECK = Text("重新检查", "重新檢查", "再確認", "Check again")

NOT_GAME_HINT = Text(
    "刚才选的文件夹里没有魔兽世界无限服的程序（_forever_\\Wow.exe），请重新选择。",
    "剛才選的資料夾裡沒有魔獸世界無限服的程式（_forever_\\Wow.exe），請重新選擇。",
    "選択したフォルダーに World of Warcraft（_forever_\\Wow.exe）が見つかりません。選び直してください。",
    "The folder you chose does not contain World of Warcraft (_forever_\\Wow.exe). Choose again.",
)
NETWORK_HINT = Text(
    "不支持网络位置上的游戏目录，请选择本机硬盘上的文件夹。",
    "不支援網路位置上的遊戲目錄，請選擇本機硬碟上的資料夾。",
    "ネットワーク上のゲームフォルダーには対応していません。このPC のドライブにあるフォルダーを選んでください。",
    "Game folders on network locations are not supported. Choose a folder on a local drive.",
)

MANUAL_STEPS = Text(
    (
        "1. 点下面的两个按钮，打开两个文件夹。",
        "2. 把第一个文件夹里的 AzerLator 文件夹拖进 AddOns 文件夹。",
        "3. Windows 询问权限时，点「继续」。",
        "4. 回到这里，点「重新检查」。",
    ),
    (
        "1. 點下面的兩個按鈕，打開兩個資料夾。",
        "2. 把第一個資料夾裡的 AzerLator 資料夾拖進 AddOns 資料夾。",
        "3. Windows 詢問權限時，點「繼續」。",
        "4. 回到這裡，點「重新檢查」。",
    ),
    (
        "1. 下の 2 つのボタンを押して、2 つのフォルダーを開きます。",
        "2. 1 つ目のフォルダーにある AzerLator フォルダーを AddOns フォルダーへドラッグします。",
        "3. Windows がアクセス許可を求めたら「続行」を押します。",
        "4. ここに戻って「再確認」を押します。",
    ),
    (
        "1. Click the two buttons below to open two folders.",
        "2. Drag the AzerLator folder from the first folder into the AddOns folder.",
        "3. When Windows asks for permission, click Continue.",
        "4. Come back here and click “Check again”.",
    ),
)

WAITING_TITLE = Text(
    "正在等待游戏里的色块", "正在等待遊戲裡的色塊", "ゲーム内のカラーブロックを待っています",
    "Waiting for the color block in the game",
)
WAITING_NOTE = Text(
    "进入游戏后，小窗会自动出现在游戏画面上。第一次使用时，请在下面的「翻译服务」一栏选一个。",
    "進入遊戲後，小視窗會自動出現在遊戲畫面上。第一次使用時，請在下面的「翻譯服務」一欄選一個。",
    "ゲームに入ると、オーバーレイがゲーム画面の上に自動で表示されます。初めて使うときは、下の「翻訳サービス」から一つ選んでください。",
    "Once you enter the game, the overlay appears over the game screen by itself. On first use, choose one "
    "under “Translation service” below.",
)
SHOWN_TITLE = Text(
    "已读到游戏里的色块，小窗正在游戏画面上显示",
    "已讀到遊戲裡的色塊，小視窗正在遊戲畫面上顯示",
    "ゲーム内のカラーブロックを読み取りました。オーバーレイをゲーム画面に表示しています",
    "Color block found. The overlay is showing over the game",
)
SHOWN_NOTE = Text(
    "想暂时关掉整个 AzerLator，请在游戏的插件列表里取消勾选 AzerLator，然后在聊天框输入 /reload。",
    "想暫時關掉整個 AzerLator，請在遊戲的插件清單裡取消勾選 AzerLator，然後在聊天框輸入 /reload。",
    "AzerLator 全体を一時的に止めるには、ゲームのアドオン一覧で AzerLator のチェックを外し、チャット欄に /reload と入力してください。",
    "To switch all of AzerLator off for a while, untick AzerLator in the game’s AddOns list, then type /reload "
    "in the chat box.",
)
LEGACY_TITLE = Text(
    "游戏里的色块是旧版本，现在不能翻译",
    "遊戲裡的色塊是舊版本，現在無法翻譯",
    "ゲーム内のカラーブロックが古いバージョンのため、翻訳できません",
    "The color block in the game is an old version, so translation is off",
)
LEGACY_UPDATE_NOTE = Text(
    "请点下面的「更新色块」，然后在游戏聊天框输入 /reload。",
    "請點下面的「更新色塊」，然後在遊戲聊天框輸入 /reload。",
    "下の「カラーブロックを更新」を押してから、ゲームのチャット欄に /reload と入力してください。",
    "Click “Update color block” below, then type /reload in the game chat box.",
)
LEGACY_UPDATED_NOTE = Text(
    "色块文件已经更新，请在游戏聊天框输入 /reload。",
    "色塊檔案已經更新，請在遊戲聊天框輸入 /reload。",
    "カラーブロックのファイルを更新しました。ゲームのチャット欄に /reload と入力してください。",
    "The color block files are up to date. Type /reload in the game chat box.",
)
LEGACY_INSTALL_NOTE = Text(
    "请点下面的「安装色块」，然后在游戏聊天框输入 /reload。",
    "請點下面的「安裝色塊」，然後在遊戲聊天框輸入 /reload。",
    "下の「カラーブロックをインストール」を押してから、ゲームのチャット欄に /reload と入力してください。",
    "Click “Install color block” below, then type /reload in the game chat box.",
)
LEGACY_CHOOSE_NOTE = Text(
    "请先在下面选择游戏目录，再安装色块。",
    "請先在下面選擇遊戲目錄，再安裝色塊。",
    "先に下でゲームフォルダーを選んでから、カラーブロックをインストールしてください。",
    "Choose the game folder below first, then install the color block.",
)
LEGACY_MANUAL_NOTE = Text(
    "请按下面的步骤手动复制色块，然后在游戏聊天框输入 /reload。",
    "請依下面的步驟手動複製色塊，然後在遊戲聊天框輸入 /reload。",
    "下の手順でカラーブロックを手動でコピーしてから、ゲームのチャット欄に /reload と入力してください。",
    "Copy the color block by hand with the steps below, then type /reload in the game chat box.",
)
LEGACY_UNKNOWN_NOTE = Text(
    "请在下面的「游戏里的色块」一栏更新色块，然后在游戏聊天框输入 /reload。",
    "請在下面的「遊戲裡的色塊」一欄更新色塊，然後在遊戲聊天框輸入 /reload。",
    "下の「ゲーム内のカラーブロック」でカラーブロックを更新してから、ゲームのチャット欄に /reload と入力してください。",
    "Update the color block under “Color block in the game” below, then type /reload in the game chat box.",
)
NEWER_TITLE = Text(
    "游戏里的色块比这个程序新，现在不能翻译",
    "遊戲裡的色塊比這個程式新，現在無法翻譯",
    "ゲーム内のカラーブロックがこのプログラムより新しいため、翻訳できません",
    "The color block in the game is newer than this program, so translation is off",
)
NEWER_NOTE = Text(
    "请运行新版的 AzerLator 安装程序。",
    "請執行新版的 AzerLator 安裝程式。",
    "新しい AzerLator のインストーラーを実行してください。",
    "Run the latest AzerLator installer.",
)

INSTALLED_NOW_RESULT = Text(
    "色块已安装。进入游戏后，色块会出现在游戏画面的角落，小窗随之显示。",
    "色塊已安裝。進入遊戲後，色塊會出現在遊戲畫面的角落，小視窗隨之顯示。",
    "カラーブロックをインストールしました。ゲームに入ると画面の隅にカラーブロックが表示され、オーバーレイも表示されます。",
    "Color block installed. Once you enter the game, it appears in a corner of the screen and the overlay "
    "shows up with it.",
)
INSTALLED_NOW_RUNNING_RESULT = Text(
    "色块已安装。游戏正在运行，请在游戏聊天框输入 /reload，新的色块才会生效。",
    "色塊已安裝。遊戲正在執行，請在遊戲聊天框輸入 /reload，新的色塊才會生效。",
    "カラーブロックをインストールしました。ゲームが実行中です。新しいカラーブロックを有効にするには、ゲームのチャット欄に /reload と入力してください。",
    "Color block installed. The game is running, so type /reload in the game chat box to load the new color "
    "block.",
)
SAME_RESULT = Text(
    "色块已安装，版本一致。", "色塊已安裝，版本一致。", "カラーブロックはインストール済みで、バージョンも一致しています。",
    "Color block installed and up to date.",
)
DIFFERENT_RESULT = Text(
    "游戏目录里的色块不是当前版本，需要更新。",
    "遊戲目錄裡的色塊不是目前的版本，需要更新。",
    "ゲームフォルダーのカラーブロックが現在のバージョンと違います。更新が必要です。",
    "The color block in the game folder is not the current version and needs an update.",
)
MISSING_RESULT = Text(
    "这个游戏目录里还没有安装色块。",
    "這個遊戲目錄裡還沒有安裝色塊。",
    "このゲームフォルダーにはまだカラーブロックがインストールされていません。",
    "The color block is not installed in this game folder yet.",
)
NOT_FOUND_RESULT = Text(
    "没有找到魔兽世界的安装位置。请点「选择游戏目录」，选中魔兽世界的安装文件夹，它通常叫 World of Warcraft。",
    "沒有找到魔獸世界的安裝位置。請點「選擇遊戲目錄」，選取魔獸世界的安裝資料夾，它通常叫 World of Warcraft。",
    "World of Warcraft のインストール先が見つかりません。「ゲームフォルダーを選択」を押して、インストールフォルダー"
    "（通常は World of Warcraft という名前）を選んでください。",
    "Could not find where World of Warcraft is installed. Click “Choose game folder” and select its "
    "installation folder, usually named World of Warcraft.",
)
NOT_WRITABLE_RESULT = Text(
    "没有权限写入游戏目录，请按下面的步骤手动复制：",
    "沒有權限寫入遊戲目錄，請依下面的步驟手動複製：",
    "ゲームフォルダーに書き込む権限がありません。下の手順で手動でコピーしてください：",
    "No permission to write to the game folder. Copy the files by hand with the steps below:",
)
LINKED_RESULT = Text(
    "游戏目录里的 AzerLator 文件夹是一个链接，不能自动写入。请按下面的步骤手动复制：",
    "遊戲目錄裡的 AzerLator 資料夾是一個連結，無法自動寫入。請依下面的步驟手動複製：",
    "ゲームフォルダーの AzerLator フォルダーがリンクのため、自動では書き込めません。下の手順で手動でコピーしてください：",
    "The AzerLator folder in the game folder is a link, so it cannot be written automatically. Copy the files "
    "by hand with the steps below:",
)

SERVICE_HEADING = Text("翻译服务", "翻譯服務", "翻訳サービス", "Translation service")
CHOICE_MICROSOFT = Text(
    "微软翻译（免费，不用 Key）",
    "微軟翻譯（免費，不用 Key）",
    "Microsoft 翻訳（無料、キー不要）",
    "Microsoft Translator (free, no key)",
)
CHOICE_GOOGLE = Text(
    "谷歌翻译（免费，不用 Key）",
    "Google 翻譯（免費，不用 Key）",
    "Google 翻訳（無料、キー不要）",
    "Google Translate (free, no key)",
)
CHOICE_OPENAI = Text(
    "OpenAI 或兼容接口（要 API Key，更懂游戏用语）",
    "OpenAI 或相容介面（要 API Key，更懂遊戲用語）",
    "OpenAI または互換エンドポイント（APIキーが必要、ゲーム用語に強い）",
    "OpenAI or compatible endpoint (needs an API key, knows game terms better)",
)
CHOICE_NOTE = Text(
    "微软和谷歌用的不是公开接口，可能随时失效或被限制。聊天会发给你选的公司，对方可能保存这些文字。",
    "微軟和 Google 用的不是公開介面，可能隨時失效或被限制。聊天會傳送給你選的公司，對方可能保存這些文字。",
    "Microsoft と Google は公開 API ではないため、突然使えなくなったり制限されたりすることがあります。"
    "チャットは選んだ会社に送信され、保存される可能性があります。",
    "Microsoft and Google are used through non-public endpoints, which may stop working or be limited at any "
    "time. Chat is sent to the company you choose, which may keep the text.",
)
SERVICE_NOTE = Text(
    "聊天会发送给这里填写的接口来翻译。接口地址留空时使用 OpenAI。API Key 加密保存在这台电脑上。",
    "聊天會傳送給這裡填寫的介面來翻譯。介面位址留空時使用 OpenAI。API Key 會加密儲存在這台電腦上。",
    "チャットは、ここで設定したエンドポイントに送信されて翻訳されます。エンドポイントを空欄にすると OpenAI を使います。"
    "APIキーは暗号化してこのPCに保存されます。",
    "Chat is sent to the endpoint set here for translation. Leave the endpoint empty to use OpenAI. The API key "
    "is stored encrypted on this computer.",
)
BASE_URL_LABEL = Text("接口地址", "介面位址", "エンドポイント", "Endpoint URL")
KEY_LABEL = Text("API Key", "API Key", "APIキー", "API key")
MODEL_LABEL = Text("翻译模型", "翻譯模型", "翻訳モデル", "Translation model")
REFRESH_MODELS = Text("保存并刷新模型", "儲存並重新整理模型", "保存してモデルを更新", "Save and refresh models")
KEY_SAVED_HINT = Text(
    "已保存。要更换时填入新的 API Key", "已儲存。要更換時填入新的 API Key", "保存済み。変更するときだけ入力",
    "Saved. Type a new key to replace it",
)
KEY_MISSING_HINT = Text("还没有保存", "尚未儲存", "未保存", "Not saved yet")
SERVICE_LOADING = Text(
    "正在查询可用模型…", "正在查詢可用模型…", "利用できるモデルを確認しています…", "Loading available models…",
)
SERVICE_SAVED = Text(
    "已保存，小窗现在使用这里的设置。",
    "已儲存，小視窗現在使用這裡的設定。",
    "保存しました。オーバーレイはこの設定を使います。",
    "Saved. The overlay now uses these settings.",
)
SERVICE_SAVED_FOR_LATER = Text(
    "已保存，现在可以选用 OpenAI 或兼容接口。",
    "已儲存，現在可以選用 OpenAI 或相容介面。",
    "保存しました。OpenAI または互換エンドポイントを選べるようになりました。",
    "Saved. You can now choose OpenAI or a compatible endpoint.",
)
SET_BY_CHANNEL = Text("按频道设置…", "依頻道設定…", "チャンネルごとに設定…", "Set by channel…")
ENTER_KEY = Text("填写 API Key…", "填寫 API Key…", "APIキーを入力…", "Enter API key…")
CHANGE_KEY = Text(
    "修改 API Key 或模型…", "修改 API Key 或模型…", "APIキーまたはモデルを変更…", "Change API key or model…",
)
CHANNELS_TITLE = Text(
    "按频道设置翻译服务", "依頻道設定翻譯服務", "チャンネルごとの翻訳サービス", "Translation service by channel",
)
FOLLOW_DEFAULT = Text("默认（{}）", "預設（{}）", "既定（{}）", "Default ({})")
WHISPER_ROW = Text(
    "密语（角色和战网）",
    "悄悄話（角色和 Battle.net）",
    "ウィスパー（キャラクターと Battle.net）",
    "Whispers (character and Battle.net)",
)
OTHER_CHANNELS = Text("其他编号频道", "其他編號頻道", "その他の番号付きチャンネル", "Other numbered channels")
OTHER_CHANNELS_NOTE = Text(
    "频道里有人说过话后，会出现在这里。",
    "頻道裡有人說過話後，會出現在這裡。",
    "発言があったチャンネルがここに表示されます。",
    "A channel appears here after someone has spoken in it.",
)
CHANNELS_PRIVACY = Text(
    "每个频道的聊天只发给它选的公司，微软和谷歌可能保存这些文字。",
    "每個頻道的聊天只會傳送給它選的公司，微軟和 Google 可能保存這些文字。",
    "各チャンネルのチャットは、選んだ会社だけに送信されます。Microsoft と Google は保存する可能性があります。",
    "Each channel’s chat is sent only to the company chosen for it. Microsoft and Google may keep the text.",
)
CHANNELS_TICK_NOTE = Text(
    "哪些频道要翻译，在小窗的「频道」里勾选。",
    "哪些頻道要翻譯，在小視窗的「頻道」裡勾選。",
    "翻訳するチャンネルは、オーバーレイの「チャンネル」で選びます。",
    "Tick the channels to translate under “Channels” in the overlay.",
)
OPENAI_NEEDS_KEY = Text(
    "要让频道用 OpenAI，请先在主窗口填写 API Key。",
    "要讓頻道使用 OpenAI，請先在主視窗填寫 API Key。",
    "チャンネルで OpenAI を使うには、先にメインウィンドウで APIキーを入力してください。",
    "To use OpenAI for a channel, first enter an API key in the main window.",
)
SERVICE_CHOOSE_MODEL = Text(
    "请选择翻译模型。", "請選擇翻譯模型。", "翻訳モデルを選んでください。", "Choose a translation model.",
)
SERVICE_TYPE_MODEL = Text(
    "此接口不提供模型列表，请在「翻译模型」里填写模型名并按回车。",
    "此介面不提供模型清單，請在「翻譯模型」裡填寫模型名稱並按 Enter。",
    "このエンドポイントはモデル一覧を提供していません。「翻訳モデル」にモデル名を入力して Enter を押してください。",
    "This endpoint does not list its models. Type a model name under “Translation model” and press Enter.",
)

SETTING_UNSAVED = Text(
    "没能保存设置。", "無法儲存設定。", "設定を保存できませんでした。", "Could not save the setting.",
)

STYLE_HEADING = Text("翻译风格", "翻譯風格", "翻訳スタイル", "Translation style")
SAVE_STYLE = Text("保存风格", "儲存風格", "スタイルを保存", "Save style")
RESET_STYLE = Text("恢复默认", "恢復預設", "既定に戻す", "Reset to default")
STYLE_SAVED = Text(
    "翻译风格已保存，下条请求生效。",
    "翻譯風格已儲存，下一次請求起生效。",
    "翻訳スタイルを保存しました。次のリクエストから反映されます。",
    "Translation style saved. It applies from the next request.",
)
STYLE_UNSUPPORTED = Text(
    "微软和谷歌翻译不支持翻译风格",
    "微軟和 Google 翻譯不支援翻譯風格",
    "Microsoft 翻訳と Google 翻訳は翻訳スタイルに対応していません",
    "Microsoft and Google do not support translation styles",
)
STYLE_RESET = Text(
    "下条请求将使用默认翻译风格。",
    "下一次請求將使用預設翻譯風格。",
    "次のリクエストから既定の翻訳スタイルを使います。",
    "The next request will use the default translation style.",
)

USAGE_HEADING = Text("token 用量", "token 用量", "トークン使用量", "Token usage")
USAGE_NOTE = Text(
    "只统计本机发出的翻译请求，不显示费用。实际用量和账单以厂商官网为准。",
    "只統計本機發出的翻譯請求，不顯示費用。實際用量和帳單以廠商官網為準。",
    "このPCから送った翻訳リクエストだけを集計します。料金は表示しません。実際の使用量と請求は提供元のサイトで確認してください。",
    "Counts only the translation requests sent from this computer and shows no cost. For actual usage and "
    "billing, check your provider’s website.",
)
USAGE_COLUMNS = Text(
    ("日期", "请求", "输入", "输出", "未统计"),
    ("日期", "請求", "輸入", "輸出", "未統計"),
    ("日付", "リクエスト", "入力", "出力", "未集計"),
    ("Date", "Requests", "Input", "Output", "Uncounted"),
)
USAGE_DAY = Text("{:%m-%d}", "{:%m-%d}", "{:%m-%d}", "{:%m-%d}")
USAGE_TODAY = Text("{:%m-%d}（今天）", "{:%m-%d}（今天）", "{:%m-%d}（今日）", "{:%m-%d} (today)")
USAGE_COUNT = Text("{:,}", "{:,}", "{:,}", "{:,}")
LIMIT_LABEL = Text("每日上限（token）", "每日上限（token）", "1 日の上限（トークン）", "Daily limit (tokens)")
SAVE_LIMIT = Text("保存上限", "儲存上限", "上限を保存", "Save limit")
LIMIT_NOTE = Text(
    "输入和输出合计达到上限后，当天暂停实时翻译，第二天自动恢复。留空表示不设上限。"
    "写英文回复不受限制。不返回用量的接口无法计入上限。微软和谷歌翻译不计入用量和每日上限。",
    "輸入和輸出合計達到上限後，當天暫停即時翻譯，第二天自動恢復。留空表示不設上限。"
    "寫英文回覆不受限制。不回傳用量的介面無法計入上限。微軟和 Google 翻譯不計入用量和每日上限。",
    "入力と出力の合計が上限に達すると、その日のリアルタイム翻訳を停止し、翌日に自動で再開します。空欄にすると上限なしです。"
    "英語での返信には上限がかかりません。使用量を返さないエンドポイントは上限に数えられません。"
    "Microsoft 翻訳と Google 翻訳は使用量と 1 日の上限に数えません。",
    "Once input and output together reach the limit, live translation pauses for the rest of the day and "
    "resumes by itself the next day. Leave it empty for no limit. Writing replies in English is not limited. "
    "Endpoints that do not report usage cannot be counted toward the limit. Microsoft and Google do not count "
    "toward usage or the daily limit.",
)
LIMIT_INVALID = Text(
    "每日上限请填写整数，留空表示不设上限。",
    "每日上限請填寫整數，留空表示不設上限。",
    "1 日の上限には整数を入力してください。空欄にすると上限なしです。",
    "Enter a whole number for the daily limit, or leave it empty for no limit.",
)
LIMIT_SAVED = Text(
    "每日上限已保存。", "每日上限已儲存。", "1 日の上限を保存しました。", "Daily limit saved.",
)
LIMIT_REMOVED = Text(
    "已取消每日上限。", "已取消每日上限。", "1 日の上限を解除しました。", "Daily limit removed.",
)

LANGUAGE_HEADING = Text("语言", "語言", "言語", "Language")
UI_LANGUAGE_LABEL = Text("界面语言", "介面語言", "表示言語", "Interface language")
TARGET_LANGUAGE_LABEL = Text("译文语言", "譯文語言", "翻訳先の言語", "Translation language")
TARGET_LANGUAGE_NOTE = Text(
    "聊天会译成译文语言，写回复时的草稿也用它来写。",
    "聊天會譯成譯文語言，寫回覆時的草稿也用它來寫。",
    "チャットは翻訳先の言語に翻訳されます。返信の下書きもこの言語で書いてください。",
    "Chat is translated into this language, and you write your reply drafts in it.",
)
RESTART_NOTE = Text(
    "重新启动 AzerLator 后生效。游戏正在运行时，色块设置页要在游戏里输入 /reload 后才换语言。",
    "重新啟動 AzerLator 後生效。遊戲正在執行時，色塊設定頁要在遊戲裡輸入 /reload 後才會換語言。",
    "AzerLator を再起動すると反映されます。ゲームの実行中は、ゲーム内で /reload と入力するとカラーブロックの設定画面の言語が切り替わります。",
    "Takes effect after you restart AzerLator. If the game is running, type /reload in the game to switch the "
    "language of the color block settings page.",
)
LANGUAGE_UNSAVED_NOTE = Text(
    "没能保存语言设置。", "無法儲存語言設定。", "言語の設定を保存できませんでした。",
    "Could not save the language settings.",
)

HISTORY_HEADING = Text("翻译历史", "翻譯歷史", "翻訳履歴", "Translation history")
HISTORY_SAVE_LABEL = Text("保存翻译历史", "儲存翻譯歷史", "翻訳履歴を保存する", "Save translation history")
HISTORY_NOTE = Text(
    "把译文保存在这台电脑上，加密存放，只有你现在登录的系统账户能读取。"
    "历史里有其他玩家的聊天，默认不保存。",
    "把譯文儲存在這台電腦上，加密存放，只有你現在登入的系統帳戶能讀取。"
    "歷史裡有其他玩家的聊天，預設不儲存。",
    "訳文をこのPC に暗号化して保存します。読めるのは、いまサインインしている Windows アカウントだけです。"
    "履歴にはほかのプレイヤーのチャットが含まれるため、既定では保存しません。",
    "Saves translations on this computer, encrypted so that only the Windows account you are signed in to can "
    "read them. The history contains other players’ chat, so it is off by default.",
)
HISTORY_WHISPERS_LABEL = Text(
    "历史中包含密语", "歷史中包含悄悄話", "履歴にウィスパーを含める", "Include whispers in the history",
)
HISTORY_RETENTION_LABEL = Text("保留时间", "保留時間", "保存期間", "Keep for")
HISTORY_RETENTION_CHOICE = Text("{} 天", "{} 天", "{} 日", "{} days")
HISTORY_VIEW = Text("查看历史", "查看歷史", "履歴を見る", "View history")
HISTORY_EXPORT = Text("导出…", "匯出…", "エクスポート…", "Export…")
HISTORY_CLEAR = Text("清除历史", "清除歷史", "履歴を消去", "Clear history")
HISTORY_EXPORT_TITLE = Text(
    "导出翻译历史", "匯出翻譯歷史", "翻訳履歴をエクスポート", "Export translation history",
)
HISTORY_EXPORT_WARNING = Text(
    "导出的文件里有其他玩家的聊天，没有加密。请不要随意公开或转发。\n\n继续导出吗？",
    "匯出的檔案裡有其他玩家的聊天，沒有加密。請不要隨意公開或轉傳。\n\n要繼續匯出嗎？",
    "エクスポートしたファイルにはほかのプレイヤーのチャットが含まれ、暗号化されていません。"
    "むやみに公開したり転送したりしないでください。\n\nエクスポートを続けますか？",
    "The exported file contains other players’ chat and is not encrypted. Do not publish or forward it "
    "carelessly.\n\nContinue exporting?",
)
HISTORY_EXPORT_FILE_NAME = Text(
    "AzerLator 翻译历史 {}.csv", "AzerLator 翻譯歷史 {}.csv", "AzerLator 翻訳履歴 {}.csv",
    "AzerLator translation history {}.csv",
)
HISTORY_EXPORT_FILE_TYPE = Text("CSV 表格", "CSV 表格", "CSV ファイル", "CSV file")
HISTORY_EXPORTING = Text("正在导出…", "正在匯出…", "エクスポートしています…", "Exporting…")
HISTORY_EXPORTED = Text("已导出 {} 条。", "已匯出 {} 筆。", "{} 件をエクスポートしました。", "Exported {} entries.")
HISTORY_EXPORT_FAILED = Text(
    "没能导出，请换一个位置再试。",
    "無法匯出，請換一個位置再試。",
    "エクスポートできませんでした。保存先を変えてもう一度お試しください。",
    "Could not export. Try another location.",
)
HISTORY_CLEAR_TITLE = Text("清除翻译历史", "清除翻譯歷史", "翻訳履歴を消去", "Clear translation history")
HISTORY_CLEAR_QUESTION = Text(
    "清除保存在这台电脑上的全部翻译历史？清除后无法恢复。已经导出的文件不受影响。",
    "要清除儲存在這台電腦上的全部翻譯歷史嗎？清除後無法復原。已經匯出的檔案不受影響。",
    "このPC に保存された翻訳履歴をすべて消去しますか？消去すると元に戻せません。エクスポート済みのファイルは残ります。",
    "Clear all translation history saved on this computer? This cannot be undone. Files you already exported "
    "are not affected.",
)
HISTORY_CLEARED = Text(
    "翻译历史已清除。", "翻譯歷史已清除。", "翻訳履歴を消去しました。", "Translation history cleared.",
)
HISTORY_CLEAR_FAILED = Text(
    "有历史文件没能清除，请稍后再试。",
    "有歷史檔案無法清除，請稍後再試。",
    "消去できなかった履歴ファイルがあります。しばらくしてからもう一度お試しください。",
    "Some history files could not be cleared. Try again later.",
)
HISTORY_CSV_HEADER = Text(
    ("时间", "频道", "玩家名", "原文", "译文"),
    ("時間", "頻道", "玩家名稱", "原文", "譯文"),
    ("時刻", "チャンネル", "プレイヤー名", "原文", "訳文"),
    ("Time", "Channel", "Player", "Original", "Translation"),
)
HISTORY_REPLY_LABEL = Text("我的回复", "我的回覆", "自分の返信", "My reply")
HISTORY_WINDOW_TITLE = Text(
    "AzerLator 翻译历史", "AzerLator 翻譯歷史", "AzerLator 翻訳履歴", "AzerLator translation history",
)
HISTORY_PREVIOUS_DAY = Text("◀ 前一天", "◀ 前一天", "◀ 前の日", "◀ Previous day")
HISTORY_NEXT_DAY = Text("后一天 ▶", "後一天 ▶", "次の日 ▶", "Next day ▶")
HISTORY_DAY_LINE = Text("{}（共 {} 条）", "{}（共 {} 筆）", "{}（{} 件）", "{} ({} entries)")
HISTORY_DAY_LINE_UNREADABLE = Text(
    "{}（共 {} 条，有 {} 条读不出）", "{}（共 {} 筆，有 {} 筆讀不出）", "{}（{} 件、うち {} 件は読み取れません）",
    "{} ({} entries, {} unreadable)",
)
HISTORY_LOADING = Text("正在读取…", "正在讀取…", "読み込んでいます…", "Loading…")
HISTORY_EMPTY = Text(
    "还没有保存的翻译历史。", "還沒有儲存的翻譯歷史。", "保存された翻訳履歴はまだありません。",
    "No translation history saved yet.",
)
HISTORY_CHAT_LINE = Text("{}  [{}] {}：{}", "{}  [{}] {}：{}", "{}  [{}] {}：{}", "{}  [{}] {}: {}")
HISTORY_REPLY_LINE = Text("{}  [{}] {}", "{}  [{}] {}", "{}  [{}] {}", "{}  [{}] {}")

TRAY_OPEN_WINDOW = Text("打开主窗口", "打開主視窗", "メインウィンドウを開く", "Open main window")
TRAY_OPEN_LOGS = Text("打开日志文件夹", "打開日誌資料夾", "ログフォルダーを開く", "Open log folder")
TRAY_QUIT = Text("退出 AzerLator", "結束 AzerLator", "AzerLator を終了", "Quit AzerLator")

text = catalog(globals())
