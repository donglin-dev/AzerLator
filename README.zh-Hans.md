# AzerLingo

<img src="assets/icon/azerlingo.svg" width="96" alt="AzerLingo 图标：一座雪山和一条山路">

[English](README.md) | **简体中文** | [繁體中文](README.zh-Hant.md) | [日本語](README.ja.md)

**看不懂队友在说什么？AzerLingo 把《魔兽世界》里的聊天实时译成你的语言，显示在游戏画面上的一个小窗里。** 你用自己的语言写一句话，它也能帮你译成英文去回复。免费，开源，给 Windows 上的美服无限服用。

![游戏画面左上方是 AzerLingo 的小窗，里面是五条聊天的中文译文和英文原文；左下方是游戏自己的聊天框，显示同样五条英文聊天](docs/images/hero.zh-Hans.png)

## 它能做什么

### 聊天进来，译文跟着出现

![动图：游戏聊天框里出现一条英文聊天，小窗里先显示「翻译中…」，一两秒后换成中文译文](docs/images/live-translation.zh-Hans.gif)

别人在附近、小队、公会或频道里说话，小窗里先出现「翻译中…」，随后换成译文，原文留在下面对照。`brb` 这类常见缩写不用联网，直接给出意思。遇到游戏里的行话，译文下面会多一行解释。

### 用自己的语言写回复

<img src="docs/images/reply.zh-Hans.png" width="520" alt="小窗的「写英文回复」页：上面的草稿框里是一句中文，下面的英文预览框里是译出的英文，右下角是「复制英文」按钮">

在「写英文回复」页写一句草稿，点「预览英文」，再点「复制英文」，回到游戏里粘贴、按回车。发不发、发什么，都由你自己决定。

### 它是怎样工作的

![示意图：游戏里的聊天画进色块，AzerLingo 读取屏幕上的色块，把聊天发给你选的翻译接口，译文显示在小窗里](docs/images/how-it-works.zh-Hans.svg)

AzerLingo 有两部分：游戏里的「色块」，和 Windows 上的小窗、主窗口。色块是画面下方角落里的一小条彩色方格，游戏把聊天画在里面。小窗读取屏幕上这一小块画面，把聊天交给你选的翻译接口，再把译文显示出来。它不读游戏内存，也不改游戏文件。

![游戏画面的左下角：聊天框下面有一条很小的彩色方格，下方是把它放大后的样子](docs/images/color-block.png)

接口、翻译风格、用量和历史这些不常改的设置，都在主窗口里：

<img src="docs/images/main-window.zh-Hans.png" width="360" alt="AzerLingo 的主窗口：从上到下是运行状态、游戏里的色块、翻译服务、翻译风格和 token 用量">

## 先准备一个 API Key

翻译由大模型接口完成，现在需要你自备 API Key：到 OpenAI 或其他提供 OpenAI 兼容接口的厂商申请一个，翻译的费用由厂商向你收取。以后计划加入免费翻译的功能。

## 下载和安装

1. 到本项目的 [Releases 页面](../../releases)下载最新的 `AzerLingo-<版本>-setup.exe`。安装包只在这里发布。
2. 双击安装，选语言。不需要管理员权限。结束页的「启动 AzerLingo 并安装游戏里的色块」保持勾选，AzerLingo 会找到游戏并把色块装进去。
3. 在主窗口的「翻译服务」一栏填入 API Key，点「保存并刷新模型」，选一个翻译模型。
4. 进游戏。游戏本来就开着的话，在聊天框输入 `/reload`。画面下方的角上出现色块，小窗跟着出现，就装好了。

<details>
<summary>想核对安装包的校验值</summary>

在 Releases 页面一并下载 `SHA256SUMS.txt`，然后在 PowerShell 里运行：

```powershell
Get-FileHash <文件> -Algorithm SHA256
```

输出的 `Hash` 和 `SHA256SUMS.txt` 里的 SHA256 一致，文件就是完整的。安装程序没有代码签名，Windows SmartScreen 可能会拦一下，处理办法见[使用说明](docs/user-guide.zh-Hans.md)。

</details>

找不到游戏目录、游戏目录不可写这些情况，[使用说明](docs/user-guide.zh-Hans.md)里有办法。

## 使用

1. 从开始菜单启动 AzerLingo，进游戏。小窗读到色块后自己出现。
2. 点小窗标题栏的「已暂停」，开始实时翻译。
3. 要回复时切到「写英文回复」页，写草稿、预览、复制，回游戏粘贴。

密语默认不翻译，可以在设置里打开。色块的大小和位置、翻译风格、每日用量上限、翻译历史这些，都写在[使用说明](docs/user-guide.zh-Hans.md)里。

## 支持的语言

- **界面语言**：简体中文、繁體中文、日本語、English。用其他语言的玩家选 English。
- **译文语言**：简体中文、繁體中文、日本語、한국어、Español、Português (Brasil)。聊天不论原文是什么语言，都译成你选的语言。
- 界面文字，简体中文、繁体中文和日文的译文，还有回复页写出的英文，由作者核对。**韩文、西班牙文和葡萄牙文的译文没有懂这些语言的人核对过**，发现不妥欢迎提 Issue。

## 隐私

- 发给翻译接口的只有聊天正文：要翻译的那一条、同频道最近几条、你写的翻译风格和回复草稿。发言人的名字和你的角色名不会发送。
- 设置和加密后的 API Key 保存在你的电脑上。翻译历史默认不保存。
- 除此之外不上传任何数据，没有统计和遥测，也不会自己联网检查更新。

细节见[使用说明](docs/user-guide.zh-Hans.md)的「隐私和数据」一节。

## 更新和卸载

- **更新**：新版本发在 [Releases 页面](../../releases)，下载后直接运行，设置和 API Key 保留。AzerLingo 没有自动更新。
- **退出**：关闭主窗口只是把它收进托盘。在托盘图标的右键菜单或主窗口底部点「退出 AzerLingo」才是退出。
- **卸载**：从「设置 → 应用」卸载。卸载程序会问要不要一并删除设置和 API Key，并删掉装进游戏的色块。

## 问题反馈

遇到问题、觉得哪句译得不对，提个 [Issue](../../issues) 就行。别贴 API Key，也别贴带有其他玩家聊天的截图和日志。安全问题按 [SECURITY.md](SECURITY.md) 私下报告。

## 许可证和文档

AzerLingo 以 [MIT 许可证](LICENSE)发布，图标和界面是这个项目自己画的。安装包里带的 Python、Tcl/Tk、OpenSSL、httpx、思源黑体等第三方组件各有自己的许可证，见[第三方许可证清单](docs/third-party-licenses.md)和 [THIRD-PARTY-NOTICES](packaging/THIRD-PARTY-NOTICES.txt)。

- [使用说明](docs/user-guide.zh-Hans.md)：各项功能的细节。
- [开发说明](docs/development.md)：从源码运行、测试和构建安装程序（英文）。
