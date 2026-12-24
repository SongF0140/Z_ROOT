---
name: z-skill
description: 用户初次组建 Z_ROOT、选择接入配套的 Z_SKILL 仓库或已有技能库时使用。检查目标，按授权克隆并核对来源。普通项目续接不触发。
---

# 把配套技能库接入 Z_ROOT

从本技能所在目录向上三级找到 Z_ROOT。以它为工作目录运行 `python -B zroot.py guide`，检查 `z_skill`。即使用户克隆的是 Z_ROOT 的分叉，默认上游始终是 [SongF0140/Z_SKILL](https://github.com/SongF0140/Z_SKILL)。

1. 已有内容、文件或联接时保留原件，不拉取、不改远端、不覆盖、不挪动。现有联接可继续指向外部源库。只在用户同意后核对其真实来源。
2. 只有 `missing` 或 `empty` 可接入。用一句话询问“要把 SongF0140 的配套技能库下载到当前总根的 Z_SKILL 子目录吗？这一步只下载，稍后再选要启用的技能。” 用户已经明确同意本次克隆时无需再问。可选择跳过。
3. 获准后再次确认入口仍是空目录或缺失，在 Z_ROOT 根目录执行下面两条命令。不要在上一级建平行仓库，不使用强制参数，不把仓库作为父库的子模块提交。

```sh
git clone https://github.com/SongF0140/Z_SKILL.git Z_SKILL
git -C Z_SKILL remote get-url origin
```

4. 核对仓库地址和 `Z_SKILL/README.md`。失败时保留现状，解释网络或权限问题，继续完成不依赖技能库的部分。不得索要令牌或引导用户绕过访问限制。
5. 告知用户源库已就位。按需先读说明并提出适合当前目标的技能。运行安装器、建立联接、接管现有 Skill 或启用 MCP 均另行确认。
