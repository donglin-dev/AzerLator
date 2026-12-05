# 安装程序语言文件的来源

安装程序和卸载程序自带的界面文字来自 Inno Setup 官方的语言文件。四个文件都取自官方仓库的同一个标签，按原样复制，没有做任何修改。

- 仓库标签：`is-7_1_1`，对应 Inno Setup 7.1.1
- 提交编号：`2527da77ff7983514f535d19391a748c5d898336`
- 四个文件都与本机 Inno Setup 7.1.1 安装目录里的同名文件逐字节相同（`Default.isl` 在安装目录下，其余三个在 `Languages` 文件夹里）。

| 文件 | 语言 | 来源网址 | SHA-256 |
| --- | --- | --- | --- |
| `Default.isl` | 英文 | https://raw.githubusercontent.com/jrsoftware/issrc/is-7_1_1/Files/Default.isl | `f2bbf8236200fd41919ac9cfde05841066ae4194deb36d06dc9445fdef99883b` |
| `ChineseSimplified.isl` | 简体中文 | https://raw.githubusercontent.com/jrsoftware/issrc/is-7_1_1/Files/Languages/ChineseSimplified.isl | `e0b0b350e2245f3c5e65586dfe43d574f6e7f06f2261149aba284954b3fc9a8d` |
| `ChineseTraditional.isl` | 繁体中文 | https://raw.githubusercontent.com/jrsoftware/issrc/is-7_1_1/Files/Languages/ChineseTraditional.isl | `031684fc769259291fd563338b5abe20b7753c88ab5a2976b83a80788deb8455` |
| `Japanese.isl` | 日文 | https://raw.githubusercontent.com/jrsoftware/issrc/is-7_1_1/Files/Languages/Japanese.isl | `4b5b3343eaf1a04c768979e92648e9080b2d0888f187c7a4300cc7ac89b2fc22` |

繁体中文、日文和英文三个文件于 2026-11-29 从上表的网址取得，取得后算出的哈希与本机安装目录里的文件一致。简体中文的文件是 2026-11-27 取得的。

文件开头以 `;` 开头的几行是原文件自带的翻译者和版本说明，按许可证要求保留，不属于本项目写的注释。`tests/test_installer_script.py` 核对四个文件的 SHA-256，防止它们被改动。`.gitattributes` 里把它们标成 `-text`，git 不改换行符。

本项目自己写的安装程序文字不在这些文件里，在 `packaging/installer.iss` 的 `[CustomMessages]` 一节，每条写齐四种语言。

## 许可证

Inno Setup License：https://github.com/jrsoftware/issrc/blob/is-7_1_1/license.txt

这份许可证允许为任何用途使用和再分发，要求保留原有的版权声明。
