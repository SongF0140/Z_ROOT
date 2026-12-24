# Z_ROOT · 面向 Orca / Codex 的个人本地工作流

没有网页，不需要配置前端，也不用学一堆命令。

克隆或解压后，直接用 **Orca、Codex、Claude Code 或 Antigravity** 打开 `Z_ROOT` 文件夹，发下面这一句话：

> 先读 AGENTS.md，了解一下我平时做什么领域、愿意让你看的目录和资料，帮我做成适合我自己的个人本地工作流。先给我看方案，等我确认再写入。

需要 Python 3.10+（仅用标准库）和能读本机文件、运行命令的 Agent 客户端。克隆本身不会改动你的电脑或客户端设置。

## 拆开后会发生什么

1. **读懂你的领域**
   Agent 先问你做什么领域、最近最想推进什么、愿意授权它只读查看哪些现有目录或资料。不扫用户主目录、不搬家、不读凭据。
2. **做成你自己的本地工作流**
   围绕你的实际领域（科研、嵌入式、写作、设计、剪辑、运营、开发或任意自定义领域），Agent 会帮你整理出一套本地工作流：
   - 平时分哪几个阶段推进（例如：拆解 → 执行 → 验证 → 归档）
   - 从哪拿输入、交付什么产物、收工前怎么自查
   - 哪些动作必须先问你确认
   - 绑定你的工作区、项目目录、角色分工和常用技能
3. **预览后落盘**
   确认方案后，才会写入本机的 `Z_MANAGER/local.json`、`Z_MANAGER/WORKFLOW.md` 和项目档案。重复执行会保留已有进度，不会覆盖旧数据。
4. **日常直接干活**
   以后你在任意已登记的项目目录打开 Orca 或 Codex，直接说“继续”。Agent 会自动取回**这个项目的上次进度 + 你这个领域的本地工作流**，按你的标准往下做、自查、经你同意再保存进度。

## 配套技能库 Z_SKILL（可选）

建好工作流后，自带的 [z-skill 引导](.agents/skills/z-skill/SKILL.md) 会询问是否把 [SongF0140/Z_SKILL](https://github.com/SongF0140/Z_SKILL) 克隆到当前 `Z_ROOT/Z_SKILL` 子目录。已有目录或指向外部源库的联接会原样保留；没有权限也可以直接跳过。克隆后先审查再决定启用哪些技能。

## 跨目录自动接续（可选）

希望以后直接从同级工程目录开新会话就能识别项目和工作流，可让 Agent 在将长期保留的 `Z_ROOT` 里为你启用的客户端接入用户级规则：

- 支持 `codex` 与 `antigravity`（Orca 中使用 Gemini 时选 `antigravity`）
- 默认只预览路径、内容和备份位置，确认后才写入，并可随时撤销（详见 [templates/client.md](templates/client.md)）

## 本机目录分工

| 位置 | 用途 |
| --- | --- |
| `Z_MANAGER` | 核心程序、本机配置 `local.json`、生成的个人工作流手册 `WORKFLOW.md` |
| `Z_PROJECTS` | `records/` 下的项目档案（含进度、下一步、成果与证据） |
| `Z_WORKSPACE` | 本机工作区入口；已有工程可继续留在原位或同级目录 |
| `Z_KNOWLEDGE`、`Z_MATERIALS`、`Z_RESOURCES` | 你的知识、资料与资源 |
| `Z_SKILL` | 本机技能库入口，可独立维护 Git 历史 |
| `Z_MEMORY` | 私人记忆区，不参与项目匹配或技能盘点 |

Git 与分发包采用默认全忽略 + 显式白名单，只收录通用模板与核心代码。你的配置、项目档案、工作流手册、资料和 `Z_SKILL` 都不会进入仓库。

---

## 供 Agent 调用的命令参考

所有命令均在 `Z_ROOT` 目录执行，使用 UTF-8 JSON（部分系统将 `python` 命名为 `python3`）。

```sh
python -B zroot.py guide                                     # 检查是否已初始化及 Z_SKILL 状态
python -B zroot.py plan examples/organization.json           # 只读预览示例方案与工作流
python -B zroot.py plan Z_MANAGER/request.json               # 预览用户方案
python -B zroot.py apply Z_MANAGER/request.json --confirm "<confirm>"
python -B zroot.py workflow                                  # 查看全部本地工作流
python -B zroot.py workflow --domain <领域标识>              # 查看某个领域的工作流
python -B zroot.py workflow --cwd "<项目或领域目录>"          # 按目录查看对应工作流
python -B zroot.py roles                                     # 查看角色职责
python -B zroot.py inventory --skill package=.agents/skills  # 只读盘点显式指定的 Skill / MCP
python -B zroot.py client                                    # 生成临时会话指引
python -B zroot.py connect --client codex --client antigravity
python -B zroot.py context --cwd "<项目目录>" --brief        # 定位项目并取回摘要与领域工作流
python -B zroot.py checkpoint --cwd "<项目目录>" --expect "<revision>" --resume "..." --next "..."
```

说明：
- `--skill "来源=技能父目录"` 与 `--mcp "来源=配置文件"` 可重复传入；TOML 解析需 Python 3.11+。
- `inventory` 只报名称、来源、摘要与状态（`single` / `duplicate` / `conflict` / `incomplete` / `declared` / `not_found`），不运行脚本、不连接服务、不读凭据。
- `connect` 写入前会自动备份到目标旁的 `.z-root-backups`，加 `--remove` 可精确撤销。

## 测试与打包

```sh
python -B -X utf8 -m unittest discover -s tests
python -B tools/pack.py
```

打包按显式白名单输出 `Z_MANAGER/releases/Z_ROOT.zip`，不含本机数据与 `Z_SKILL`。
