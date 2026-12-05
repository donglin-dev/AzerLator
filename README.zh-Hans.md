# AzerLingo

<img src="assets/icon/azerlingo.svg" width="96" alt="AzerLingo 图标：一座雪山和一条山路">

[English](README.md) | **简体中文** | [繁體中文](README.zh-Hant.md) | [日本語](README.ja.md)

**在美服打魔兽，队友打的字看不懂？AzerLingo 把游戏里的聊天译成你的语言，直接显示在游戏画面上的一个小窗里。** 想回话，就用自己的语言写一句，它译成英文，你粘贴进游戏。免费，开源，Windows 上的美服无限服可用。

![游戏画面左上方是 AzerLingo 的小窗，里面是五条聊天的中文译文和英文原文；左下方是游戏自己的聊天框，显示同样五条英文聊天](docs/images/hero.zh-Hans.png)

## 它能做什么

### 别人说话，译文跟着出现

![动图：游戏聊天框里出现一条英文聊天，小窗里先显示「翻译中…」，一两秒后换成中文译文](docs/images/live-translation.zh-Hans.gif)

附近、小队、公会、频道里有人说话，小窗里先出现「翻译中…」，接口返回后换成译文，原文留在下面对照。`brb` 这种缩写查的是自带的词典，不联网，立刻显示。碰到游戏里的行话，译文下面多一行解释，比如上面图里的 `LF1M`。

### 用自己的语言回话

<img src="docs/images/reply.zh-Hans.png" width="520" alt="小窗的「写英文回复」页：上面的草稿框里是一句中文，下面的英文预览框里是译出的英文，右下角是「复制英文」按钮">

切到「写英文回复」页，写一句草稿，点「预览英文」，看着没问题就点「复制英文」，回游戏粘贴。回车由你自己按，AzerLingo 不替你发消息。

### 它靠一小条色块读聊天

![示意图：游戏里的聊天画进色块，AzerLingo 读取屏幕上的色块，把聊天发给你选的翻译接口，译文显示在小窗里](docs/images/how-it-works.zh-Hans.svg)

AzerLingo 有两部分：游戏里的「色块」，和 Windows 上的小窗、主窗口。游戏把聊天画成画面角落里的一小条彩色方格，小窗截下屏幕上这一小块，解出文字，交给你选的翻译接口，再把译文显示出来。它不读游戏内存，不改游戏文件。

![游戏画面的左下角：聊天框下面有一条很小的彩色方格，下方是把它放大后的样子](docs/images/color-block.png)

色块就这么大：宽不到 200 像素，没有新消息时只剩底下一到三行。

接口地址、翻译风格、每天的用量上限、翻译历史，这些不常动的设置在主窗口里：

<img src="docs/images/main-window.zh-Hans.png" width="360" alt="AzerLingo 的主窗口：从上到下是运行状态、游戏里的色块、翻译服务、翻译风格和 token 用量">

## 要自备 API Key

翻译靠大模型接口，Key 得你自己准备：到 OpenAI 或其他提供 OpenAI 兼容接口的厂商申请一个，翻译的费用由厂商向你收。主窗口会显示最近 7 天用了多少 token，也可以设一个每天的上限，到了就暂停实时翻译。免费翻译的功能在计划里，还没做。

## 下载和安装

1. 到 [Releases 页面](../../releases)下载最新的 `AzerLingo-<版本>-setup.exe`。安装包只在这里发布，别处的不是我们放的。
2. 双击安装，选语言，不需要管理员权限。最后一页的「启动 AzerLingo 并安装游戏里的色块」留着别取消，AzerLingo 会自己找到游戏，把色块装进去。
3. 在主窗口的「翻译服务」一栏填入 API Key，点「保存并刷新模型」，选一个翻译模型。
4. 进游戏。游戏本来就开着的话，在聊天框输入 `/reload`。画面下方的角上出现色块，小窗跟着弹出来，就装好了。

<details>
<summary>想核对安装包的校验值</summary>

在 Releases 页面一并下载 `SHA256SUMS.txt`，然后在 PowerShell 里运行：

```powershell
Get-FileHash <文件> -Algorithm SHA256
```

输出的 `Hash` 和 `SHA256SUMS.txt` 里的 SHA256 一样，文件就没被动过。安装程序没有代码签名，Windows SmartScreen 多半会拦一下，怎么放行见[使用说明](docs/user-guide.zh-Hans.md)。

</details>

AzerLingo 找不到游戏目录，或者游戏目录写不进去？[使用说明](docs/user-guide.zh-Hans.md)里有办法。

## 使用

1. 从开始菜单启动 AzerLingo，进游戏。小窗读到色块就自己出现。
2. 点小窗标题栏的「已暂停」，开始实时翻译。
3. 要回复时切到「写英文回复」页，写草稿、预览、复制，回游戏粘贴。

密语默认不翻译，想翻就在设置里打开。色块的大小和位置、翻译风格、每日用量上限、翻译历史怎么调，都写在[使用说明](docs/user-guide.zh-Hans.md)里。

## 支持的语言

- **界面语言**：简体中文、繁體中文、日本語、English。别的语言的玩家选 English。
- **译文语言**：简体中文、繁體中文、日本語、한국어、Español、Português (Brasil)。原文是什么语言都行，一律译成你选的那种。
- 界面文字，简体中文、繁体中文和日文的译文，还有回复页写出的英文，作者自己核对过。**韩文、西班牙文和葡萄牙文的译文没有懂这些语言的人核对过**，读着别扭的地方请提 Issue。

## 隐私

- 发给翻译接口的只有文字：要翻译的那一条聊天、同频道最近几条、你写的翻译风格和回复草稿。谁说的、你的角色叫什么，都不发。
- 设置和加密后的 API Key 只存在你的电脑上。翻译历史默认不存。
- 别的什么都不上传。没有统计，没有遥测，也不会自己联网检查更新。

细节见[使用说明](docs/user-guide.zh-Hans.md)的「隐私和数据」一节。

## 更新和卸载

- **更新**：没有自动更新。新版本发在 [Releases 页面](../../releases)，下载后直接运行，设置和 API Key 都留着。
- **退出**：点主窗口的「×」只是把它收进托盘。真要退出，在托盘图标的右键菜单或主窗口底部点「退出 AzerLingo」。
- **卸载**：从「设置 → 应用」卸载。卸载程序会问要不要连设置和 API Key 一起删，并把装进游戏的色块删掉。

## 问题反馈

用着不对劲，或者哪句译得离谱，提个 [Issue](../../issues)。别贴 API Key，也别贴带着其他玩家聊天的截图和日志。安全问题别公开发，按 [SECURITY.md](SECURITY.md) 私下报告。

## 许可证和文档

AzerLingo 用 [MIT 许可证](LICENSE)发布，图标和界面是这个项目自己画的。安装包里带的 Python、Tcl/Tk、OpenSSL、httpx、思源黑体等第三方组件各有自己的许可证，见[第三方许可证清单](docs/third-party-licenses.md)和 [THIRD-PARTY-NOTICES](packaging/THIRD-PARTY-NOTICES.txt)。

- [使用说明](docs/user-guide.zh-Hans.md)：各项功能的细节。
- [开发说明](docs/development.md)：从源码运行、测试和构建安装程序（英文）。
