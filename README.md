# Z_ROOT · 让你的 Agent 接手自己的工作

克隆仓库或解压后，用已有的 Agent 打开 Z_ROOT 文件夹。将下面这句话发给它。

> 先读根目录的 AGENTS.md，帮我从最近最想完成的一件事开始建立自己的组织。一次只问一个问题。优先复用我已有的项目，先给我看分工和将写入的文件，等我确认。

如果你已经知道目标，可以直接接上一句，比方说“我想把两年的拍摄整理成一次摄影展，选片和印刷由不同的人复核”。Agent 会围绕这件事安排职责。你不需要先选行业、填表或安装前端。

需要能读本机文件、运行命令的客户端，以及 Python 3.10 或更高版本。程序只用标准库，命令在 Z_ROOT 目录执行。部分系统将 `python` 命名为 `python3`。克隆本身不会启动程序或更改客户端。

## 第一次会发生什么

1. Agent 运行 `python -B zroot.py guide`。它先确认目标，再按需核实项目在哪、哪些能力可以盘点、谁来验收。仅有目标时，先建立协调、通用执行和复核三项职责。
2. Agent 经你同意后把需求写到本机的 `Z_MANAGER/request.json`。它会根据领域添加执行角色。也可以增加自己的角色，列出希望复用的 Skill 和 MCP 服务。
3. `plan` 给出分工、目录与待写文件。核对后由 Agent 用同次预览的 `confirm` 执行 `apply`。目标、路径或配置有冲突时先停下来，不替换旧记录。重复应用同一需求会保留已经写下的进度。
4. 进入项目目录，告诉 Agent “继续上次的项目”。它核对项目、下一步和证据。收工时经你同意再写回本机进度。

角色表示谁承担什么职责。一个 Agent 可以分步完成，若要实际调用其他模型、安装工具或修改全局指令，需要另外授权。

## 先看一份只读示例

```sh
python -B zroot.py guide
python -B zroot.py plan examples/organization.json
```

[示例](examples/organization.json) 把社区散步指南拆成观察和编辑两项工作，另有一位资料整理员。预览中的 `new_directories` 是待建入口，`writes` 是将写入的文件。只想了解流程，看到这里即可。正式使用时请让 Agent 换成你的需求。

最小需求只有 `{"goal": "举办第一次摄影展"}`。有项目时在 `projects` 里填入标识、名称、领域、实际目录和下一步。项目标识以小写英文字母开头，可含数字和短横线。项目和工作区目录须已存在，使用相对 Z_ROOT 的路径或本机绝对路径。比如 `../PHOTO_WORKSPACE` 是同级工作区，`../PHOTO_WORKSPACE/exhibit` 是其中一个项目。请登记真实目录，避免使用联接。

确认实际方案时用以下命令。将尖括号内外整段替换成刚才预览返回的值。摘要用于发现变化，授权仍由你决定。

```sh
python -B zroot.py plan Z_MANAGER/request.json
python -B zroot.py apply Z_MANAGER/request.json --confirm "<confirm>"
python -B zroot.py roles
```

## 让 Z_SKILL 统筹现有能力

Z_SKILL 是组织的能力入口。默认位置是本仓库内的 `Z_ROOT/Z_SKILL/`，可以在这里单独维护它的 Git 历史。首次引导会检查入口是否为空。若你已有目录或指向外部源库的联接，保留原布局。

首次组建后，内置的 [z-skill 引导](.agents/skills/z-skill/SKILL.md) 会询问是否接入 [SongF0140/Z_SKILL](https://github.com/SongF0140/Z_SKILL)。同意后，Agent 会从当前 Z_ROOT 根目录执行 `git clone https://github.com/SongF0140/Z_SKILL.git Z_SKILL`。该子目录从父仓库和分发包排除。没有权限可直接跳过。克隆后先审查再决定是否安装，子库按自己的方式同步。

先指出你愿意检查的目录和配置。下例只检查随包提供的技能，默认不搜索用户主目录。

```sh
python -B zroot.py inventory --skill package=.agents/skills
```

可重复传入 `--skill "来源=技能父目录"` 和 `--mcp "来源=配置文件"`。把来源换成短标识，如 `codex` 或 `orca`。技能父目录的下一层应是含有 SKILL.md 的目录。MCP 支持 JSON 和 TOML，读取 TOML 需要 Python 3.11 及以上。

- 对同名技能，`single` 表示一个实际位置，`duplicate` 表示多处内容相同，`conflict` 表示内容不同，`incomplete` 表示无法完整比较。遇到冲突先选用哪一份，原件留在原处。
- 盘点按角色的 `skills` 和 `tools` 核对名称。`declared` 只表示配置中声明了服务，`not_found` 只表示本次没有找到。盘点不会运行脚本、连接服务、合并或删除文件。
- 盘点需要在本机读取获准的文件内容。输出只列名称、来源标识、摘要、状态与提示，不回显配置值。敏感文件识别有局限，请只授权适合检查的来源。

## 换个客户端继续

希望以后从同级目录直接说“继续上次的项目”，请让 Agent 在将长期保留的 Z_ROOT 内执行 `python -B zroot.py connect --client codex --client antigravity`。可以只选一个。默认只预览，核对实际路径后再确认。Orca 使用哪个后端，就接入该后端。只有客户端有权访问的项目能正常续接。

临时会话可用 `python -B zroot.py client` 生成一段指引。两种方式都包含本机路径，详见[接入与撤销](templates/client.md)。

在项目的任意子目录运行 `python -B "<Z_ROOT 绝对目录>/zroot.py" context`。命中唯一项目时再加 `--brief`，即可取得上次进度和下一步。位置冲突先核对，未命中时不加载其他项目。保存前按[交接规范](templates/agent.md)核对记录版本。

## 文件和回退

| 位置 | 用途 |
| --- | --- |
| Z_MANAGER | 程序、需求和本机组织配置 local.json |
| Z_PROJECTS | records 下的项目档案，按需记录[成果及证据](templates/result.json) |
| Z_WORKSPACE | 本机工作摘要与成果入口，开发工程可留在同级目录 |
| Z_KNOWLEDGE、Z_MATERIALS、Z_RESOURCES | 自己的知识、资料与资源 |
| Z_SKILL | 本机技能库入口，允许独立维护 |
| Z_MEMORY | 私人记忆，不参与项目匹配或技能盘点 |

Git 和分发包只收录清单内的通用文件。请另行备份本机配置、项目档案和成果。试用时可以单独解压一份，回退时换回旧目录即可。已有数据先备份再应用。不要把个人内容写进受版本管理的模板、示例或源码。

## 验证和分发

```sh
python -B -X utf8 -m unittest discover -s tests
python -B tools/pack.py --agent-only
```

生成的 `Z_MANAGER/releases/Z_ROOT-agent.zip` 可在没有私有技能库的电脑上使用。完整源码另外保留旧版可选工作台，含 init.py 的副本可用 `python init.py --open` 刷新。无前端包省略该入口。开发范围见[验收要求](specs/requirements/R-004-agent-first.md)。
