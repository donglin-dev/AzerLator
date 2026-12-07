from azerlator.interface_text import Text, catalog

KEY_REJECTED_OPENAI = Text(
    "请检查 OpenAI API Key 和项目权限。",
    "請檢查 OpenAI API Key 和專案權限。",
    "OpenAI の APIキーとプロジェクトの権限を確認してください。",
    "Check your OpenAI API key and project permissions.",
)
KEY_REJECTED = Text(
    "请检查 {} 的 API Key 是否对应当前接口地址。",
    "請檢查 {} 的 API Key 是否對應目前的介面位址。",
    "{} の APIキーが現在のエンドポイントのものか確認してください。",
    "Check that the {} API key belongs to the current endpoint.",
)
QUOTA_EXCEEDED = Text(
    "{} API 额度不足，请检查用量和账单。",
    "{} API 額度不足，請檢查用量和帳單。",
    "{} API の利用枠が不足しています。使用量と請求を確認してください。",
    "The {} API quota is used up. Check your usage and billing.",
)
RATE_LIMITED = Text(
    "{} API 请求过于频繁，请稍后重试。",
    "{} API 請求過於頻繁，請稍後再試。",
    "{} API へのリクエストが多すぎます。しばらくしてからもう一度お試しください。",
    "Too many requests to the {} API. Try again shortly.",
)
MODEL_UNAVAILABLE_REFRESH = Text(
    "所选模型不可用，请刷新列表后重新选择。",
    "所選模型無法使用，請重新整理清單後再選擇。",
    "選択したモデルは使えません。一覧を更新して選び直してください。",
    "The selected model is not available. Refresh the list and choose again.",
)
REQUEST_FAILED = Text(
    "{} API 请求失败。",
    "{} API 請求失敗。",
    "{} API へのリクエストに失敗しました。",
    "The {} API request failed.",
)
INVALID_STREAM_EVENT = Text(
    "{} 返回的翻译事件格式无效。",
    "{} 傳回的翻譯事件格式無效。",
    "{} から返された翻訳イベントの形式が正しくありません。",
    "{} returned a translation event in an invalid format.",
)
KEY_REQUIRED = Text(
    "请配置有效的 API Key。",
    "請設定有效的 API Key。",
    "有効な APIキーを設定してください。",
    "Enter a valid API key.",
)
INCOMPLETE_RESULT = Text(
    "未收到完整的 {} 翻译结果。",
    "未收到完整的 {} 翻譯結果。",
    "{} から翻訳結果を最後まで受け取れませんでした。",
    "The translation from {} arrived incomplete.",
)
KEY_READ_TIMEOUT = Text(
    "等待读取 API Key 超时。",
    "等待讀取 API Key 逾時。",
    "APIキーの読み込みがタイムアウトしました。",
    "Timed out while reading the API key.",
)
BASE_URL_NOT_HTTPS = Text(
    "接口地址须以 https:// 开头",
    "介面位址須以 https:// 開頭",
    "エンドポイントは https:// で始まる必要があります",
    "The endpoint URL must start with https://",
)
BASE_URL_HAS_CREDENTIALS = Text(
    "接口地址不能包含用户名或密码",
    "介面位址不能包含使用者名稱或密碼",
    "エンドポイントにユーザー名やパスワードを含めることはできません",
    "The endpoint URL must not contain a user name or password",
)
CANNOT_CONNECT_MODELS = Text(
    "无法连接 {} 模型服务。",
    "無法連線到 {} 模型服務。",
    "{} のモデルサービスに接続できません。",
    "Could not connect to the {} model service.",
)
NO_MODEL_LIST = Text(
    "{} 不提供模型列表，请手动填写模型名。",
    "{} 不提供模型清單，請手動填寫模型名稱。",
    "{} はモデル一覧を提供していません。モデル名を入力してください。",
    "{} does not list its models. Type a model name.",
)
MODEL_LIST_UNRECOGNIZED = Text(
    "{} 返回的模型列表无法识别，请手动填写模型名。",
    "{} 傳回的模型清單無法辨識，請手動填寫模型名稱。",
    "{} から返されたモデル一覧を読み取れません。モデル名を入力してください。",
    "Could not read the model list from {}. Type a model name.",
)
MODEL_LIST_INVALID = Text(
    "{} 返回的模型列表格式无效。",
    "{} 傳回的模型清單格式無效。",
    "{} から返されたモデル一覧の形式が正しくありません。",
    "{} returned a model list in an invalid format.",
)
CHOOSE_AVAILABLE_MODEL = Text(
    "请选择一个可用的模型。",
    "請選擇一個可用的模型。",
    "利用できるモデルを選んでください。",
    "Choose an available model.",
)
MODEL_UNAVAILABLE = Text(
    "所选模型不可用，请重新选择。",
    "所選模型無法使用，請重新選擇。",
    "選択したモデルは使えません。選び直してください。",
    "The selected model is not available. Choose another one.",
)
RESPONSE_TIMEOUT = Text(
    "等待 {} 翻译响应超时。",
    "等待 {} 翻譯回應逾時。",
    "{} からの翻訳の応答がタイムアウトしました。",
    "Timed out waiting for the translation from {}.",
)
REQUEST_TIMEOUT = Text(
    "{} 翻译请求超时。",
    "{} 翻譯請求逾時。",
    "{} への翻訳リクエストがタイムアウトしました。",
    "The translation request to {} timed out.",
)
CONNECTION_LOST = Text(
    "{} 翻译连接已中断。",
    "{} 翻譯連線已中斷。",
    "{} との翻訳の接続が切れました。",
    "The translation connection to {} was interrupted.",
)
EMPTY_MESSAGE = Text(
    "待翻译的消息为空。",
    "要翻譯的訊息是空的。",
    "翻訳するメッセージが空です。",
    "The message to translate is empty.",
)
TRANSLATION_FORMAT_INVALID = Text(
    "{} 返回的译文格式无效。",
    "{} 傳回的譯文格式無效。",
    "{} から返された訳文の形式が正しくありません。",
    "{} returned a translation in an invalid format.",
)
TRANSLATION_FIELDS_INVALID = Text(
    "{} 返回的译文字段无效。",
    "{} 傳回的譯文欄位無效。",
    "{} から返された訳文の項目が正しくありません。",
    "{} returned a translation with invalid fields.",
)
TRANSLATION_MISSING = Text(
    "{} 返回的结果缺少译文。",
    "{} 傳回的結果缺少譯文。",
    "{} から返された結果に訳文がありません。",
    "The result from {} has no translation.",
)
EXPLANATION_INVALID = Text(
    "{} 返回的术语解释格式无效。",
    "{} 傳回的術語解釋格式無效。",
    "{} から返された用語の説明の形式が正しくありません。",
    "{} returned a term explanation in an invalid format.",
)
MICROSOFT_NAME = Text(
    "微软翻译",
    "微軟翻譯",
    "Microsoft 翻訳",
    "Microsoft Translator",
)
GOOGLE_NAME = Text(
    "谷歌翻译",
    "Google 翻譯",
    "Google 翻訳",
    "Google Translate",
)
MICROSOFT_COMPANY = Text(
    "微软",
    "微軟",
    "Microsoft",
    "Microsoft",
)
GOOGLE_COMPANY = Text(
    "谷歌",
    "Google",
    "Google",
    "Google",
)
BROWSER_REFUSED = Text(
    "{}拒绝了请求，已暂停。过一会儿再试，或换一个翻译服务。",
    "{}拒絕了請求，已暫停。過一會兒再試，或換一個翻譯服務。",
    "{} にリクエストを拒否されたため停止しました。しばらくしてから再試行するか、別の翻訳サービスを選んでください。",
    "{} refused the request, so translation is paused. Try again later or choose another translation service.",
)
BROWSER_CHANGED = Text(
    "{}的接口可能变了，已暂停。请换一个翻译服务，或查看有没有新版。",
    "{}的介面可能變了，已暫停。請換一個翻譯服務，或查看有沒有新版。",
    "{} の仕様が変わった可能性があるため停止しました。別の翻訳サービスを選ぶか、新しいバージョンを確認してください。",
    "{} may have changed, so translation is paused. Choose another translation service or check for a new version.",
)
DRAFT_TOO_LONG = Text(
    "草稿太长，最多 {} 个字符。",
    "草稿太長，最多 {} 個字元。",
    "下書きが長すぎます。{} 文字以内にしてください。",
    "The draft is too long. The limit is {} characters.",
)

text = catalog(globals())
