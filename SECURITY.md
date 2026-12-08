# 安全政策 / Security Policy

中文在前，English below.

## 报告安全问题

请用 GitHub 的私密漏洞报告功能报告安全问题，不要开公开的 Issue，也不要在讨论区或聊天群里描述细节。

1. 打开本仓库的 **Security** 页签，点 **Report a vulnerability**。也可以直接打开[私密漏洞报告的表单](../../security/advisories/new)。
2. 写明受影响的版本、复现步骤和你认为的后果。
3. 报告只有仓库的维护者能看到。问题修复并发布之前，请不要公开细节。

本项目不提供接收安全报告的邮箱。

属于安全问题的例子：

- API Key 被写进日志、设置文件或安装包，或者被发往玩家没有填写的地址。
- 其他玩家发的聊天能让 AzerLator 执行操作、打开网址或写入文件。
- 安装程序、卸载程序或色块的安装过程删除或覆盖了不属于 AzerLator 的文件。
- Releases 里的安装程序与它的 SHA256 校验值不一致。

不属于安全问题、请开普通 Issue 的例子：译文不准确、小窗位置不对、色块盖住了游戏界面。

## 报告里不要包含的内容

- 真实的 API Key。需要举例时用编造的值，例如 `sk-example`。密钥如果已经泄露，请先到厂商的后台删除它。
- 其他玩家的聊天、角色名、公会名和服务器名。
- 完整的游戏截图。色块里编码着最近的聊天内容，截图前请先关掉色块，或者裁掉画面下方的两个角。其中也有你自己发的话、收发的密语和战网好友的昵称，小窗里没有开启密语时也一样。录像和直播同样要注意。
- 导出的翻译历史文件。

日志文件 `azerlator.log` 不记录聊天、角色名和 API Key，可以附上。附上之前仍请自己看一遍。

## 支持的版本

只有 Releases 里最新的版本会收到安全修复。

## 怎样得知安全修复

AzerLator 没有自动更新，也不会联网检查新版本。安全修复随新版本发布，在 Releases 的说明里标明「安全修复」。想及时得知的话，在仓库页面点 **Watch → Custom → Releases**。安装新版本前，请按 README 的说明核对 SHA256 校验值。

## 已知的风险

对玩家有影响的已知风险写在[使用说明](docs/user-guide.zh-Hans.md)的「隐私和数据」一节。报告之前可以先看一下问题是否已经写在里面。项目做过的安全审查属于开发过程的记录，不在本仓库。

---

## Reporting a vulnerability

Please report security problems through GitHub's private vulnerability reporting. Do not open a public issue and do not describe the details in public.

1. Open the **Security** tab of this repository and click **Report a vulnerability**, or go straight to the [private report form](../../security/advisories/new).
2. Describe the affected version, the steps to reproduce and the impact you expect.
3. Only the maintainers can read the report. Please keep the details private until a fix has been released.

This project has no e-mail address for security reports.

Examples of security problems:

- The API key ends up in a log, a settings file or the installer, or is sent to an address the player did not enter.
- A chat message from another player makes AzerLator perform an action, open a link or write a file.
- The installer, the uninstaller or the color block installation deletes or overwrites files that do not belong to AzerLator.
- An installer on the Releases page does not match its SHA256 checksum.

Inaccurate translations, a misplaced overlay or a color block covering part of the game UI are not security problems. Please open a regular issue for those.

## What not to include

- A real API key. Use a made-up value such as `sk-example`. If a key has leaked, delete it in the provider's console first.
- Chat from other players, character names, guild names and realm names.
- Full game screenshots. The color block encodes recent chat, so turn the color block off first or crop the two bottom corners. This includes your own messages, whispers you send and receive, and the names of Battle.net friends, even when whispers are turned off in the overlay. The same applies to recordings and streams.
- Exported translation history files.

The log file `azerlator.log` does not record chat, character names or the API key and may be attached. Please still read it before attaching.

## Supported versions

Only the latest version on the Releases page receives security fixes.

## How to learn about security fixes

AzerLator does not update itself and does not check for new versions. Security fixes ship in new versions and are marked "Security fix" in the release notes. To be notified, click **Watch → Custom → Releases** on the repository page. Before installing a new version, verify its SHA256 checksum as described in the README.

## Known risks

The known risks that affect players are described in the [user guide](docs/user-guide.md), in the section "Privacy and data". Please check there before you report. The project's security review is a record of the development process and is not part of this repository.
