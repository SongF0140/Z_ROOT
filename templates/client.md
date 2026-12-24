# 在其他项目里接手工作

## 启用新会话自动接入

从准备长期保留的总根运行。选择实际使用的客户端，Orca 中的 Gemini 选择 Antigravity。下例同时为两个客户端预览。

```sh
python -B zroot.py connect --client codex --client antigravity
python -B zroot.py connect --client codex --client antigravity --confirm "<confirm>"
```

先查看第一条输出的路径、规则和备份。用户同意后才执行第二条，将占位符换成这次预览的摘要。再次预览的 changed 应为 false。程序只处理用户指令文件，不授予目录权限。若客户端要求确认具体命令，请先核对访问范围。

- [Codex 的指令发现](https://developers.openai.com/codex/guides/agents-md/) 使用 CODEX_HOME 下的 AGENTS.md。若 AGENTS.override.md 正在生效，程序保留现状并提示。
- [Antigravity 全局规则](https://antigravity.google/docs/rules/) 使用用户目录下的 .gemini/config/rules/z-root.md。只管理本副本创建的专属文件。

需要撤销时，在同一份 Z_ROOT 中给上述两条命令都加上 `--remove`，用撤销预览的新摘要确认。只移除本副本的指引。移动仓库前先撤销，移动后再接入。原文件备份保留在目标旁的 .z-root-backups 子目录。其他副本占用、用户修改过规则、指令文件是联接或多人同时改动时先核对。

如果客户端只读取当前仓库的指令，它从另一个目录启动时可能找不到 Z_ROOT。可以直接请它读取指定位置的 AGENTS.md。希望长期使用时，先核对客户端支持的用户级指令与读取权限，再决定是否添加下面的短指引。它只描述交接方式，不需要复制整个能力库。

## 建议放入客户端的文字

> 用户要求继续、查看或保存本地项目进度时，在当前工作目录执行 `python -B "<Z_ROOT 绝对目录>/zroot.py" context`。命中唯一项目且需要恢复时追加 `--brief`，只使用该项目摘要。遇到 ambiguous 先询问，unmatched 与 domain 不关联其他项目，blocked 停止。按需读取该仓库的 AGENTS.md。仅在用户同意记录时使用 checkpoint，冲突时重新读取。普通聊天无需加载。

## 验收与撤销

在仓库根目录运行 `python -B zroot.py client`，取返回的 `instructions` 文字即可得到本机版本。也可以手动将上文尖括号里的内容替换为真实路径，并保留引号。这段文字含本机目录，只在获准的客户端中使用。

在一个已登记的项目子目录新开会话，说“继续上次的项目”，核对项目、证据和下一步。再到无关目录确认没有带出其他内容。命令行测试只能说明目录识别正常，客户端自动注入需要在目标客户端另测。

沿用客户端原有配置。若要取消，移除本次单独增加的指引即可。切勿覆盖用户已有的协议段、托管的设置或全局技能。
