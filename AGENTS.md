# 项目规则

## 语言风格

- **文档语言**：本仓库的设计决定（`docs/adr/`）和开发说明（`docs/development.md`）用英文。README 和使用说明各有四份：英文、简体中文、繁体中文和日文，英文版的文件名不带语言后缀。其余文档用中文，包括本文件和内部仓库的全部文档。四种语言的用词以界面文字为准，翻译时对照内部仓库的术语对照表。
- **中文写作**：代码标识符、命令和专有名词保留原文。以下规则适用于中文项目文档和与用户的中文对话。Issue 标题等需要压缩表达的短文本除外。
  - 禁止使用生造的词语和生硬的搭配。优先使用读者熟悉的说法。
  - 禁止在主语和谓语之间插入大段说明，或在名词前嵌套多层修饰语。拆句并明确修饰对象。
  - 禁止直接堆叠多个名词，导致修饰关系不清。写明它们之间的关系。
  - 禁止用通常描述人或动物行为的动词来描写系统、代码或数据。写明实际发生的动作。

## 文档位置

- **两处存放**：本仓库放代码和公开的文档，包括四种语言的 README 和使用说明（`docs/user-guide.md` 和带语言后缀的另外三份）、`SECURITY.md`、开发说明（`docs/development.md`）、第三方许可证清单和设计决定（`docs/adr/`）。需求、实施计划和设计说明、验证记录和证据、安全审查、问题记录放在维护者的内部仓库。内部仓库不公开。
- **内部仓库的路径**：内部仓库沿用原来的相对路径，即 `docs/v1-requirements.md`、`docs/v2-requirements.md`、`docs/v3-requirements.md`、`docs/superpowers/`、`docs/verification/`、`docs/security/`、`docs/observed-issues.md` 和 `docs/first-push-checklist.md`。设计决定和开发说明的中文原稿、术语对照表也在内部仓库，路径是 `docs/adr-zh-Hans/`、`docs/development.zh-Hans.md` 和 `docs/translation-glossary.md`。这些路径不许出现在本仓库，测试和 pre-push 钩子会拒绝。内部仓库的位置和写入约定见内部仓库的 README。
- **设计决定**：设计决定写成 ADR。平时用中文写在内部仓库的 `docs/adr-zh-Hans/`，发布前译成英文，放进本仓库的 `docs/adr/`，两边的文件名相同。开发说明照同样的办法处理。不能访问内部仓库时，直接用英文写本仓库的 ADR。ADR 要能单独读懂，不链接内部仓库的文件。
- **能访问内部仓库时**：维护者和维护者的 Agent 把验证记录、截图、录屏和日志写进内部仓库的 `docs/verification/`，交付时报告证据在内部仓库里的路径。
- **不能访问内部仓库时**：外部贡献者看不到内部仓库，也不需要它。把执行的命令、结果和必要的截图写在拉取请求的说明里，拉取请求的说明就是证据位置。

## 代码风格

- **注释**：禁止任何代码注释。用命名和代码结构表达意图，设计决定写入 ADR。唯一的例外：GitHub 工作流文件里，用 YAML 行尾注释标出 Action 提交编号对应的版本号。

## 开发流程

- **静态防错**：发现可静态检测的错误后，添加或收紧 lint 规则，并在 CI 中执行。禁止关闭规则或压制告警来通过检查。
- **测试驱动**：新增功能、改变行为或修复缺陷时，先写测试并运行，确认它因预期原因失败。再实现最小改动，确认测试通过。重构后重新运行测试。

## 验证与交付

- **运行验证**：Agent 必须亲自运行受影响的测试、lint 和构建检查，并通过实际入口执行关键用户流程。界面改动须截图，交互流程改动须录屏。关键不变量若无法靠常规测试充分验证，须采用模型检查或其他形式化方法。
- **完成标准**：交付时报告实际执行的命令、结果和证据位置。证据放在哪里见「文档位置」。验证失败须修复后重跑。任何必需验证尚未完成时，须报告具体阻碍，且不得宣称完成。

## Skills使用时机

- 到达下列时机时，先判断Skills是否适用。若用户需要确认阶段或选择做法，推荐最相关的Skills，并给出调用名和一句理由。用户已点名Skills或已确认做法时，直接继续。测试、调试和验证由 Agent 按需执行。

### 需求与计划

- `$grilling` 在需求模糊时厘清用户、场景和问题，也可用来推敲有争议的决定。
- `$superpowers:brainstorming` 在开始新功能或改变产品行为前，确认需求、设计和验收标准。沿用已确认的需求，只追问会影响设计的缺口。
- `$superpowers:writing-plans` 在设计或需求已确认、实现涉及多个步骤时，写出实施计划和验证方法。
- `$superpowers:brainstorming` 和 `$superpowers:writing-plans` 默认把设计说明和实施计划写到 `docs/superpowers/` 下。这些文件现在放内部仓库的同一相对路径，不放本仓库。不能访问内部仓库时，把设计和计划写在 Issue 或拉取请求里。

### 实现与调试

- `$superpowers:using-git-worktrees` 在功能开发需要隔离工作区，或开始执行实施计划前使用。
- `$superpowers:executing-plans` 在用户选择由当前聊天逐项执行计划时使用。
- `$superpowers:subagent-driven-development` 在用户选择让子代理按计划分工实现和审查时使用。
- `$superpowers:dispatching-parallel-agents` 在有两项以上互不依赖、无需共享状态的任务可并行处理时推荐。
- `$superpowers:test-driven-development` 在编写功能或缺陷修复的实现代码前使用。
- `$superpowers:systematic-debugging` 在出现缺陷、测试失败或异常行为时使用，先查明原因再提出修复。

### 审查与交付

- `$superpowers:requesting-code-review` 在主要功能完成或合并前使用，按需求、计划和项目规则审查改动。
- `$superpowers:receiving-code-review` 在收到审查意见后、修改代码前使用，先核实意见是否适用。
- `$superpowers:verification-before-completion` 在宣称完成、创建提交或开 PR 前使用，运行检查并核对实际结果。
- `$superpowers:finishing-a-development-branch` 在实现和验证完成后使用，向用户确认保留分支、开 PR 或合并。

### Skills管理

- `$superpowers:using-superpowers` 在新聊天开始时使用，判断哪些Skills适用。
- `$superpowers:diagnosing-superpowers` 在Skills未触发，或用户想查明 Superpowers 流程异常的原因时使用。
- `$superpowers:writing-skills` 在创建、修改或验证可复用Skills时使用。
