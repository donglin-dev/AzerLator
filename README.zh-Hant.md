# AzerLingo

<img src="assets/icon/azerlingo.svg" width="96" alt="AzerLingo 圖示：一座雪山和一條山路">

[English](README.md) | [简体中文](README.zh-Hans.md) | **繁體中文** | [日本語](README.ja.md)

**看不懂隊友在說什麼？AzerLingo 把《魔獸世界》裡的聊天即時譯成你的語言，顯示在遊戲畫面上的一個小視窗裡。** 你用自己的語言寫一句話，它也能幫你譯成英文去回覆。免費，開源，給 Windows 上的美服無限服用。

![遊戲畫面左上方是 AzerLingo 的小視窗，裡面是五則聊天的中文譯文和英文原文；左下方是遊戲自己的聊天框，顯示同樣五則英文聊天](docs/images/hero.zh-Hant.png)

## 它能做什麼

### 聊天進來，譯文跟著出現

![動圖：遊戲聊天框裡出現一則英文聊天，小視窗裡先顯示「翻譯中…」，一兩秒後換成中文譯文](docs/images/live-translation.zh-Hant.gif)

別人用說、隊伍、公會或頻道聊天，小視窗裡先出現「翻譯中…」，隨後換成譯文，原文留在下面對照。`brb` 這類常見縮寫不用連線，直接給出意思。遇到遊戲裡的行話，譯文下面會多一行解釋。

### 用自己的語言寫回覆

<img src="docs/images/reply.zh-Hant.png" width="520" alt="小視窗的「寫英文回覆」頁：上面的草稿框裡是一句中文，下面的英文預覽框裡是譯出的英文，右下角是「複製英文」按鈕">

在「寫英文回覆」頁寫一句草稿，點「預覽英文」，再點「複製英文」，回到遊戲裡貼上、按 Enter。送不送、送什麼，都由你自己決定。

### 它是怎樣運作的

![示意圖：遊戲裡的聊天畫進色塊，AzerLingo 讀取螢幕上的色塊，把聊天傳給你選的翻譯介面，譯文顯示在小視窗裡](docs/images/how-it-works.zh-Hant.svg)

AzerLingo 有兩部分：遊戲裡的「色塊」，和 Windows 上的小視窗、主視窗。色塊是畫面下方角落裡的一小條彩色方格，遊戲把聊天畫在裡面。小視窗讀取螢幕上這一小塊畫面，把聊天交給你選的翻譯介面，再把譯文顯示出來。它不讀遊戲記憶體，也不改遊戲檔案。

![遊戲畫面的左下角：聊天框下面有一條很小的彩色方格，下方是把它放大後的樣子](docs/images/color-block.png)

介面位址、翻譯風格、用量和歷史這些不常改的設定，都在主視窗裡：

<img src="docs/images/main-window.zh-Hant.png" width="360" alt="AzerLingo 的主視窗：從上到下是執行狀態、遊戲裡的色塊、翻譯服務、翻譯風格和 token 用量">

## 先準備一個 API Key

翻譯由大模型介面完成，現在需要你自備 API Key：到 OpenAI 或其他提供 OpenAI 相容介面的廠商申請一個，翻譯的費用由廠商向你收取。以後計畫加入免費翻譯的功能。

## 下載和安裝

1. 到本專案的 [Releases 頁面](../../releases)下載最新的 `AzerLingo-<版本>-setup.exe`。安裝檔只在這裡發布。
2. 按兩下安裝，選語言。不需要系統管理員權限。結束頁的「啟動 AzerLingo 並安裝遊戲裡的色塊」保持勾選，AzerLingo 會找到遊戲並把色塊裝進去。
3. 在主視窗的「翻譯服務」一欄填入 API Key，點「儲存並重新整理模型」，選一個翻譯模型。
4. 進遊戲。遊戲本來就開著的話，在聊天框輸入 `/reload`。畫面下方的角上出現色塊，小視窗跟著出現，就裝好了。

<details>
<summary>想核對安裝檔的校驗值</summary>

在 Releases 頁面一併下載 `SHA256SUMS.txt`，然後在 PowerShell 裡執行：

```powershell
Get-FileHash <檔案> -Algorithm SHA256
```

輸出的 `Hash` 和 `SHA256SUMS.txt` 裡的 SHA256 一致，檔案就是完整的。安裝程式沒有程式碼簽章，Windows SmartScreen 可能會攔一下，處理辦法見[使用說明](docs/user-guide.zh-Hant.md)。

</details>

找不到遊戲目錄、遊戲目錄無法寫入這些情況，[使用說明](docs/user-guide.zh-Hant.md)裡有辦法。

## 使用

1. 從開始功能表啟動 AzerLingo，進遊戲。小視窗讀到色塊後自己出現。
2. 點小視窗標題列的「已暫停」，開始即時翻譯。
3. 要回覆時切到「寫英文回覆」頁，寫草稿、預覽、複製，回遊戲貼上。

悄悄話預設不翻譯，可以在設定裡開啟。色塊的大小和位置、翻譯風格、每日用量上限、翻譯歷史這些，都寫在[使用說明](docs/user-guide.zh-Hant.md)裡。

## 支援的語言

- **介面語言**：简体中文、繁體中文、日本語、English。用其他語言的玩家選 English。
- **譯文語言**：简体中文、繁體中文、日本語、한국어、Español、Português (Brasil)。聊天不論原文是什麼語言，都譯成你選的語言。
- 介面文字，簡體中文、繁體中文和日文的譯文，還有回覆頁寫出的英文，由作者核對。**韓文、西班牙文和葡萄牙文的譯文沒有懂這些語言的人核對過**，發現不妥歡迎提 Issue。

## 隱私

- 傳給翻譯介面的只有聊天正文：要翻譯的那一則、同頻道最近幾則、你寫的翻譯風格和回覆草稿。發言人的名字和你的角色名不會傳送。
- 設定和加密後的 API Key 儲存在你的電腦上。翻譯歷史預設不儲存。
- 除此之外不上傳任何資料，沒有統計和遙測，也不會自己連線檢查更新。

細節見[使用說明](docs/user-guide.zh-Hant.md)的「隱私和資料」一節。

## 更新和解除安裝

- **更新**：新版本發在 [Releases 頁面](../../releases)，下載後直接執行，設定和 API Key 保留。AzerLingo 沒有自動更新。
- **結束**：關閉主視窗只是把它收進系統匣。在系統匣圖示的右鍵選單或主視窗底部點「結束 AzerLingo」才是結束。
- **解除安裝**：從「設定 → 應用程式」解除安裝。解除安裝程式會問要不要一併刪除設定和 API Key，並刪掉裝進遊戲的色塊。

## 問題回報

遇到問題、覺得哪句譯得不對，提個 [Issue](../../issues) 就行。別貼 API Key，也別貼帶有其他玩家聊天的截圖和日誌。安全問題按 [SECURITY.md](SECURITY.md) 私下回報。

## 授權條款和文件

AzerLingo 以 [MIT 授權條款](LICENSE)發布，圖示和介面是這個專案自己畫的。安裝檔裡帶的 Python、Tcl/Tk、OpenSSL、httpx、思源黑體等第三方元件各有自己的授權條款，見[第三方授權清單](docs/third-party-licenses.md)（簡體中文）和 [THIRD-PARTY-NOTICES](packaging/THIRD-PARTY-NOTICES.txt)。

- [使用說明](docs/user-guide.zh-Hant.md)：各項功能的細節。
- [開發說明](docs/development.md)：從原始碼執行、測試和建置安裝程式（英文）。
