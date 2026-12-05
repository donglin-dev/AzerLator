# 第三方许可证清单

2026-11-30 编写。AzerLingo 自己的代码以 MIT 许可证发布（仓库根目录的 `LICENSE`，版权人写「AzerLingo contributors」）。这份清单列出安装包里带的第三方组件、只在构建和开发时使用的工具，以及它们的许可证与 MIT 发行是否相容。

版本取自 `packaging/requirements-build.txt`、`packaging/python-version.txt` 和 `packaging/inno-setup.json`。许可证名称取自各个包自带的元数据和许可证文件（本机虚拟环境里的 `*.dist-info`、Python 3.14.10 安装目录的 `LICENSE.txt`、Inno Setup 7.1.1 安装目录的 `license.txt`），没有凭记忆填写。

## 安装包里带的组件

| 组件 | 版本 | 在安装包里的位置 | 许可证 | 分发时要做的事 | 许可证文本在安装包里的位置 |
| --- | --- | --- | --- | --- | --- |
| Python 运行时和标准库 | 3.14.10 | `_internal\python314.dll`、各 `.pyd`、`base_library.zip`、`AzerLingo.exe` 里的 PYZ | PSF-2.0 | 保留 PSF 的许可证和版权声明 | `licenses\python\LICENSE.txt` |
| Microsoft C 运行库 | 随 Python | `_internal\VCRUNTIME140.dll`、`VCRUNTIME140_1.dll` | 微软可再分发代码的条款 | 不改动、不单独分发、只用于 Windows。条款写在 Python 的许可证文件里 | `licenses\python\LICENSE.txt` 的「Additional Conditions for this Windows binary build」 |
| OpenSSL | 3.5，随 Python | `_internal\libssl-3.dll`、`libcrypto-3.dll` | Apache-2.0 | 附上许可证文本 | `licenses\python\LICENSE.txt` |
| Tcl/Tk | 9.0，随 Python | `_internal\tcl90.dll`、`tcl9tk90.dll`。脚本库打包在这两个 DLL 里，产物里不再有 `_tcl_data`、`_tk_data` 文件夹 | Tcl/Tk 许可证（BSD 风格） | 保留版权声明和许可证 | `licenses\python\LICENSE.txt` |
| LibTomMath | 随 Python（Tcl 9.0 用它做大整数运算） | `_internal\libtommath.dll` | 公有领域（The LibTom license，内容同 Unlicense） | 没有要求 | 不需要 |
| libffi | 随 Python | `_internal\libffi-8.dll` | MIT | 附上版权声明和许可证 | `licenses\python\LICENSE.txt` |
| bzip2 | 随 Python | `_internal\_bz2.pyd` | bzip2 许可证（BSD 风格） | 不得冒称原作者 | `licenses\python\LICENSE.txt` |
| zlib（zlib-ng 的兼容构建） | 随 Python | `_internal\zlib1.dll` | Zlib | 二进制分发没有署名要求 | `licenses\python\incorporated-software.txt` |
| Zstandard | 随 Python | `_internal\_zstd.pyd` | BSD-3-Clause；Python 的绑定代码取自 pyzstd，也是 BSD-3-Clause | 在随附材料里复制版权声明和许可证 | 库本身在 `licenses\python\LICENSE.txt`，绑定代码在 `licenses\python\incorporated-software.txt` |
| Expat | 随 Python | `_internal\pyexpat.pyd` | MIT | 附上版权声明和许可证 | `licenses\python\incorporated-software.txt` |
| libmpdec | 随 Python | `_internal\_decimal.pyd` | BSD-2-Clause | 在随附材料里复制版权声明和许可证 | `licenses\python\incorporated-software.txt` |
| XZ Utils（liblzma） | 随 Python | `_internal\_lzma.pyd` | 0BSD 或公有领域 | 没有要求 | 不需要 |
| Python 标准库里并入的其他代码 | 随 Python | PYZ 和 `base_library.zip` | 各自不同，多为 BSD 和 MIT 风格 | 在随附材料里复制各自的声明 | `licenses\python\incorporated-software.txt` |
| PyInstaller 的引导程序和运行时模块 | 6.22.3 | `AzerLingo.exe` | GPL-2.0-or-later 加引导程序例外；运行时钩子和运行时模块是 Apache-2.0 | 引导程序例外允许不受限制地分发打包出来的程序。Apache-2.0 的部分要附上许可证文本 | `licenses\packages\pyinstaller\COPYING.txt`；Apache-2.0 的全文在 `licenses\python\LICENSE.txt` |
| httpx | 0.29.0 | PYZ | BSD-3-Clause | 在随附材料里复制版权声明和许可证 | `licenses\packages\httpx\` |
| httpcore | 1.0.9 | PYZ | BSD-3-Clause | 同上 | `licenses\packages\httpcore\` |
| h11 | 0.16.0 | PYZ | MIT | 附上版权声明和许可证 | `licenses\packages\h11\` |
| anyio | 4.16.0 | PYZ | MIT | 同上 | `licenses\packages\anyio\` |
| idna | 3.20 | PYZ | BSD-3-Clause | 在随附材料里复制版权声明和许可证 | `licenses\packages\idna\` |
| certifi | 2026.11.20 | PYZ 和 `_internal\certifi\cacert.pem` | MPL-2.0 | 说明文件按 MPL-2.0 分发，并告知从哪里取得源码。不改动文件 | `licenses\packages\certifi\`，来源写在 `THIRD-PARTY-NOTICES.txt` |
| typing_extensions | 4.16.0 | PYZ（anyio 用到时） | PSF-2.0 | 保留许可证和版权声明 | `licenses\packages\typing_extensions\` |
| Noto Sans SC（思源黑体） | 可变字体 | `_internal\azerlingo\fonts\NotoSansSC-VF.ttf` | SIL Open Font License 1.1 | 附上许可证，不单独出售，不改用保留的字体名 | `_internal\azerlingo\fonts\OFL.txt` |
| Inno Setup 的安装和卸载程序 | 7.1.1 | 安装程序本身和 `unins000.exe` | Inno Setup License | 保留程序里已有的版权声明和网址；在文档里致谢是可选的 | `THIRD-PARTY-NOTICES.txt` 里写了版权声明和网址 |
| Inno Setup 的语言文件 | 7.1.1 | 编译进安装程序 | Inno Setup License | 保留文件里的版权和译者信息。来源和哈希值见 `packaging/language-files.source.md` | 同上 |
| AzerLingo 的图标 | — | `AzerLingo.exe`、`_internal\azerlingo.ico`、`addon\AzerLingo\AzerLingo.tga` | MIT（本项目自己绘制） | — | `licenses\LICENSE.txt` |

安装包里的 DLL 一共 10 个，就是上表列出的那些：`python314.dll`、`VCRUNTIME140.dll`、`VCRUNTIME140_1.dll`、`libcrypto-3.dll`、`libssl-3.dll`、`libffi-8.dll`、`libtommath.dll`、`tcl90.dll`、`tcl9tk90.dll`、`zlib1.dll`。这份名单取自 0.5.0 正式构建的文件清单，产物检查按它核对，多一个或少一个都会让构建失败。

## 只在构建和开发时使用、不进安装包的工具

这些工具不随安装包分发，它们的许可证不影响 AzerLingo 的发行，列在这里是为了完整。

| 工具 | 许可证 | 用途 |
| --- | --- | --- |
| PyInstaller（引导程序以外的部分）、pyinstaller-hooks-contrib | GPL-2.0-or-later；钩子是 GPL-2.0-or-later 或 Apache-2.0 | 打包 |
| altgraph、pefile、build、pyproject-hooks、setuptools | MIT | 打包 |
| pywin32-ctypes | BSD-3-Clause | 打包 |
| packaging | Apache-2.0 或 BSD-2-Clause | 打包 |
| colorama | BSD-3-Clause | 打包 |
| lupa | MIT 风格 | 测试时运行色块的 Lua 代码 |
| Pillow | MIT-CMU | 导出图标、测试 |
| resvg-py | MIT | 导出图标 |
| ruff | MIT | 代码检查 |
| Inno Setup 编译器 | Inno Setup License | 编译安装程序 |

## 与 MIT 发行是否相容

结论：没有发现不相容的组件。理由如下。

- **宽松许可证（PSF-2.0、MIT、BSD、Zlib、Apache-2.0、Tcl/Tk、OFL、Inno Setup License）和公有领域（LibTomMath）**：都允许和其他许可证的程序一起分发，条件是保留各自的版权声明和许可证文本。安装包的 `licenses` 文件夹满足这一条。
- **PyInstaller（GPL）**：`AzerLingo.exe` 里嵌有 PyInstaller 的引导程序。PyInstaller 的许可证带有「引导程序例外」，写明可以把编译好的引导程序和其他程序合在一起分发，不受 GPL 的限制。所以 AzerLingo 不会因此变成 GPL。PyInstaller 本身只在构建时运行，不随安装包分发。
- **certifi（MPL-2.0）**：MPL 的要求只及于它自己的文件。`cacert.pem` 原样分发，AzerLingo 自己的代码不受影响。`THIRD-PARTY-NOTICES.txt` 写明了它的许可证和源码地址。
- **微软 C 运行库**：不是开源许可证。Python 的许可证文件说明，再分发 Python 的 Windows 二进制构建符合微软的条款，条件是不改动这些文件、不用于 Windows 以外的平台、不放进恶意程序。AzerLingo 符合。
- **思源黑体（OFL 1.1）**：字体可以随软件分发，软件本身可以用任何许可证。字体文件没有改动。

需要用户知道的两点，都不妨碍发布：

1. Apache-2.0 第 4 条要求把 `NOTICE` 文件的内容一并分发。OpenSSL 和 PyInstaller 的运行时钩子都没有 `NOTICE` 文件，所以没有额外内容要带。升级这两者时要再看一眼。
2. MIT 许可证只覆盖本项目自己的代码、文档和图标。仓库里的 `packaging/*.isl`、`src/azerlingo/fonts/` 和 `packaging/licenses/` 是第三方的文件，各按自己的许可证。

## 安装包怎样带上许可证文本

`tools/build_installer.py` 在 PyInstaller 结束后把许可证文本收集到产物目录的 `licenses` 文件夹，安装程序把整个产物目录装进 `%LOCALAPPDATA%\Programs\AzerLingo`：

| 文件 | 来源 |
| --- | --- |
| `licenses\LICENSE.txt` | 仓库的 `LICENSE` |
| `licenses\THIRD-PARTY-NOTICES.txt` | 仓库的 `packaging/THIRD-PARTY-NOTICES.txt`，英文，列出各组件、许可证和文本的位置 |
| `licenses\python\LICENSE.txt` | 构建用的 Python 安装目录里的 `LICENSE.txt`。Windows 版的这个文件除了 PSF 许可证，还带有微软运行库的条款，以及 bzip2、libffi、OpenSSL、Tcl 和 Tk 的许可证 |
| `licenses\python\incorporated-software.txt` | 仓库的 `packaging/licenses/python-incorporated-software.txt`，内容取自 Python 3.14.10 文档的「Licenses and Acknowledgements for Incorporated Software」一节 |
| `licenses\packages\<包名>\…` | 构建环境里各个包的 `*.dist-info` 中由 `License-File` 声明的文件。包括七个运行依赖和 PyInstaller |

构建环境里缺少任何一份文本时，构建中止。产物检查（`tools/artifact_check.py`）核对上面前四个文件存在，并核对每个实际带进安装包的第三方库和 PyInstaller 都有许可证文本。

## 升级时要做的事

- **升级 Python**：从新版本文档的同一节重新生成 `packaging/licenses/python-incorporated-software.txt`，并核对 `tools/artifact_check.py` 里的 DLL 清单。Python 的 DLL 名字按版本号自动变化，其余 9 个要对着新产物的文件清单核对一遍，Tcl/Tk、OpenSSL 或 zlib 换了大版本时名字会变。升到 3.14 时 Tcl/Tk 从 8.6 换成 9.0，DLL 的名字变了，还多出 `libtommath.dll`。新旧安装目录的 `LICENSE.txt` 也要比较一遍，看有没有新增的组件。
- **升级或增加依赖**：更新本清单的版本号，确认许可证没有变。新增的包要加进 `tools/artifact_check.py` 的 `ALLOWED_PACKAGES` 和 `tools/build_installer.py` 的 `LICENSED_PACKAGES`，否则产物检查不通过。
- **升级 Inno Setup**：核对 `license.txt` 有没有变化，更新 `THIRD-PARTY-NOTICES.txt` 里的版权年份。

## 比 MIT 条件更少的选择

用户的要求是「最宽松的许可证」，2026-11-30 确认用 MIT。下面的内容只作记录。当时选 MIT，因为它是最常见的宽松许可证，GitHub、各语言的包管理器和企业的合规工具都认识它。MIT 仍然有一个条件：复制或分发时要保留版权声明和许可证文本。下面几种连这个条件也没有，供改主意时参考：

| 许可证 | 与 MIT 的区别 | 要注意的地方 |
| --- | --- | --- |
| 0BSD | 文字和 MIT 相近，但去掉了「保留版权声明和许可证」的条件，别人可以不署名地使用 | 经 OSI 认可，GitHub 能识别。它仍然是一份许可证，法律上的含义清楚。想要「没有任何条件」时，这是最稳妥的选择 |
| MIT-0 | MIT 去掉署名条件的版本，效果和 0BSD 相同 | 经 OSI 认可，知名度比 0BSD 略低 |
| Unlicense | 声明把作品放入公有领域，并为不承认放弃著作权的地区附了一份无条件的许可 | 经 OSI 认可。有些国家的法律不允许放弃著作权，声明的效力有争议，部分公司因此不接受它 |
| CC0-1.0 | 放弃著作权，并附一份兜底的许可 | 明确不授予专利许可，OSI 没有认可它用于软件，不建议用于代码 |

这几种都仍然带有免责声明。它们和 MIT 的实际差别只有一点：别人用你的代码时要不要保留你的版权声明。第三方组件的要求不会因为换许可证而改变，安装包里的 `licenses` 文件夹照样要带。要改的话，替换 `LICENSE`，并修改 `pyproject.toml` 的 `license`、色块 `.toc` 的 `X-License`、`tests/test_open_source_files.py` 和四份 README 里的许可证名称。
