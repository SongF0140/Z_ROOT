---
name: z-root
description: 搭建或调整 Z_ROOT 本地工作流，盘点点名的 Skill 与 MCP，查询、继续或保存本机项目进度。普通问答和仓库开发不触发。
---

# 按请求使用 Z_ROOT

从本技能目录向上三级找到总根。已有[仓库指引](../../../AGENTS.md)时沿用权限与接续规则。以下命令默认在总根运行，项目接续始终保留工程工作目录。

## 首次搭建或调整

1. 用 `python -B zroot.py guide` 核对初始化状态。已有配置不重复采访，只补本轮变化。一次只问一个影响方向的问题，给出建议及理由，避免让用户填表。
2. 明确领域、近期目标、允许只读查看的目录和须由用户决定的操作。只看点名的材料，不搬动原件，不从说明文件的父目录猜项目根。无项目时省略 `projects`。
3. 依据真实材料整理领域说明 `summary`、推进阶段 `stages`、输入 `inputs`、交付物 `deliverables`、验收 `checks`、确认边界 `boundaries`，按需补 `skills` 与 `tools`。只设必要的 `roles`，同一助手可以分担职责，自查不可称独立验收。
4. 获准后参考[虚构示例](../../../examples/organization.json)准备 `Z_MANAGER/request.json`。该文件只留本机。已有文件先核对，不覆盖其他请求。用 `python -B zroot.py plan Z_MANAGER/request.json` 预览。
5. 展示工作流、职责、绑定入口、实际写入清单与回退办法，指出 `Z_MANAGER/local.json`、`Z_MANAGER/WORKFLOW.md` 和新项目档案的变化。用户确认具体计划后才执行 `python -B zroot.py apply Z_MANAGER/request.json --confirm "<本次摘要>"`。输入或目标状态变化就重新预览。
6. 用 `workflow`、`roles` 核对结果。有项目时在登记目录的子目录验证接续，确认能取回进度、限制和对应工作流。无法实测就说明原因。首次搭建后按 [z-skill](../z-skill/SKILL.md) 提供可选接入，跳过不影响使用。

## 只读盘点

按[命令参考](../../../README.md)给 `inventory` 逐项传入用户授权的技能父目录和 MCP 配置。报告发现项、重复、冲突、缺口和待验证项。跳过联接时请用户指定实际源目录。不要运行脚本、启动服务、读取或展示凭据，也不安装、删除或合并原件。

## 续接与保存

在当前工程按[交接指引](../../../templates/agent.md)先定位，唯一项目且需要进度时才取摘要，获准后才用同一版本保存。仅在用户要求跨目录接入时才看[客户端指引](../../../templates/client.md)。
