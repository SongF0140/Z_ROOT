from __future__ import annotations

from typing import Any

from Z_MANAGER.core import desk

__all__ = ["build_organization", "build_workflows", "render_workflow_md"]

_VERSION = 1
_GENERAL_DOMAIN = "general"
_LEAD_ID = "lead"
_REVIEW_ID = "review"
_MAX_SLUG_LEN = 48

_PROFILE_REQUIRED_KEYS = frozenset({"goal", "domains"})
_PROFILE_ALLOWED_KEYS = frozenset({"goal", "domains", "roles"})
_ROLE_REQUIRED_KEYS = frozenset({"id", "title", "mission", "domain"})
_ROLE_ALLOWED_KEYS = frozenset({"id", "title", "mission", "domain", "skills", "tools"})
_WORKFLOW_REQUIRED_KEYS = frozenset({"summary", "stages"})
_WORKFLOW_LIST_FIELDS = (
    "inputs",
    "deliverables",
    "checks",
    "boundaries",
    "skills",
    "tools",
)
_WORKFLOW_ALLOWED_KEYS = _WORKFLOW_REQUIRED_KEYS | frozenset(_WORKFLOW_LIST_FIELDS)
_LINE_BREAK_CHARS = frozenset({"\n", "\r", "\x0b", "\x0c", "\x85", "\u2028", "\u2029"})


def _check_keys(
    mapping: dict[Any, Any],
    *,
    required: frozenset[str],
    allowed: frozenset[str],
    label: str,
) -> None:
    for key in mapping:
        if not isinstance(key, str) or key not in allowed:
            raise ValueError(f"{label} 包含未知字段: {key!r}")
    missing = required - mapping.keys()
    if missing:
        raise ValueError(f"{label} 缺少必填字段: {', '.join(sorted(missing))}")


def _require_slug(value: object, field: str) -> str:
    return desk.slug(value)


def _require_line(value: object, field: str) -> str:
    value = desk.line(value)
    if any(ch in _LINE_BREAK_CHARS for ch in value):
        raise ValueError(f"{field} 禁止包含换行符")
    return value


def _require_dict(value: object, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(f"{field} 必须为字典")
    return value


def _dedupe_lines(values: object, field: str) -> list[str]:
    if not isinstance(values, list):
        raise TypeError(f"{field} 必须为列表")
    result: list[str] = []
    seen: set[str] = set()
    for idx, item in enumerate(values):
        text = _require_line(item, f"{field}[{idx}]")
        if text not in seen:
            seen.add(text)
            result.append(text)
    return result


def _allocate_executor_ids(
    executor_domains: list[str], reserved_ids: set[str]
) -> dict[str, str]:
    allocated: dict[str, str] = {}
    used = set(reserved_ids)

    for domain_id in executor_domains:
        if domain_id not in used:
            allocated[domain_id] = domain_id
            used.add(domain_id)

    for domain_id in executor_domains:
        if domain_id in allocated:
            continue
        index = 1
        while True:
            suffix = "-exec" if index == 1 else f"-exec-{index}"
            max_base = _MAX_SLUG_LEN - len(suffix)
            if max_base < 1:
                raise ValueError(f"无法为领域 {domain_id} 生成有效角色标识")
            base = domain_id[:max_base].rstrip("-")
            candidate = f"{base}{suffix}"
            try:
                valid = desk.slug(candidate)
            except ValueError:
                index += 1
                continue
            if valid not in used:
                allocated[domain_id] = valid
                used.add(valid)
                break
            index += 1

    return allocated


def _build_default_roles(
    goal: str, domains: dict[str, str]
) -> tuple[list[dict[str, Any]], set[str]]:
    non_general_domains = [
        domain_id for domain_id in domains if domain_id != _GENERAL_DOMAIN
    ]
    executor_domains = non_general_domains or [_GENERAL_DOMAIN]
    lead_mission = (
        f"围绕「{goal}」拆解任务，约定负责人、交付物与验收条件。"
        "遇到权限或范围变化，先请用户决定。"
    )

    lead_role: dict[str, Any] = {
        "id": _LEAD_ID,
        "title": "协调人",
        "mission": lead_mission,
        "domain": _GENERAL_DOMAIN,
        "skills": [],
        "tools": [],
    }

    review_role: dict[str, Any] = {
        "id": _REVIEW_ID,
        "title": "独立验收人",
        "mission": (
            f"独立于执行过程，对照目标「{goal}」与既定要求核查各阶段产出，"
            "指出遗漏、偏差与潜在风险，给出通过或返工结论，不直接替代执行。"
        ),
        "domain": _GENERAL_DOMAIN,
        "skills": [],
        "tools": [],
    }

    used_ids: set[str] = {_LEAD_ID, _REVIEW_ID}
    executor_ids = _allocate_executor_ids(executor_domains, used_ids)

    roles: list[dict[str, Any]] = [lead_role, review_role]
    for domain_id in executor_domains:
        role_id = executor_ids[domain_id]
        used_ids.add(role_id)
        domain_name = domains[domain_id]
        mission = (
            f"负责「{domain_name}」的执行，记录依据、交付物和未测项，将证据交给验收人。"
        )
        roles.append(
            {
                "id": role_id,
                "title": f"{domain_name}执行人",
                "mission": mission,
                "domain": domain_id,
                "skills": [],
                "tools": [],
            }
        )

    return roles, used_ids


def build_organization(profile: dict[str, Any]) -> dict[str, Any]:
    """Validate user-supplied JSON and return an independent organization plan."""
    try:
        return _build(profile)
    except TypeError as error:
        raise ValueError(str(error)) from error


def _build(profile: dict[str, Any]) -> dict[str, Any]:
    _require_dict(profile, "profile")

    _check_keys(
        profile,
        required=_PROFILE_REQUIRED_KEYS,
        allowed=_PROFILE_ALLOWED_KEYS,
        label="profile",
    )

    goal = _require_line(profile["goal"], "goal")

    raw_domains = profile["domains"]
    if not isinstance(raw_domains, dict) or not raw_domains:
        raise ValueError("domains 必须为非空字典")

    normalized_domains: dict[str, str] = {}
    for raw_key, raw_name in raw_domains.items():
        domain_id = _require_slug(raw_key, "domains 键")
        if domain_id in normalized_domains:
            raise ValueError(f"domains 存在重复标识: {domain_id}")
        normalized_domains[domain_id] = _require_line(raw_name, f"domains[{domain_id}]")

    domains = {key: normalized_domains[key] for key in sorted(normalized_domains)}
    roles, used_ids = _build_default_roles(goal, domains)

    if "roles" in profile:
        raw_roles = profile["roles"]
        if not isinstance(raw_roles, list):
            raise ValueError("roles 必须为列表")
        for idx, raw_role in enumerate(raw_roles):
            _require_dict(raw_role, f"roles[{idx}]")
            _check_keys(
                raw_role,
                required=_ROLE_REQUIRED_KEYS,
                allowed=_ROLE_ALLOWED_KEYS,
                label=f"roles[{idx}]",
            )
            role_id = _require_slug(raw_role["id"], f"roles[{idx}].id")
            if role_id in used_ids:
                raise ValueError(f"角色标识重复或覆盖默认角色: {role_id}")
            title = _require_line(raw_role["title"], f"roles[{idx}].title")
            mission = _require_line(raw_role["mission"], f"roles[{idx}].mission")
            domain = _require_slug(raw_role["domain"], f"roles[{idx}].domain")
            if domain != _GENERAL_DOMAIN and domain not in domains:
                raise ValueError(f"roles[{idx}].domain 未在 domains 中声明: {domain}")
            skills = (
                _dedupe_lines(raw_role["skills"], f"roles[{idx}].skills")
                if "skills" in raw_role
                else []
            )
            tools = (
                _dedupe_lines(raw_role["tools"], f"roles[{idx}].tools")
                if "tools" in raw_role
                else []
            )
            used_ids.add(role_id)
            roles.append(
                {
                    "id": role_id,
                    "title": title,
                    "mission": mission,
                    "domain": domain,
                    "skills": skills,
                    "tools": tools,
                }
            )

    return {
        "version": _VERSION,
        "goal": goal,
        "domains": domains,
        "roles": roles,
    }


def _workflow_dict(value: object, field: str) -> dict[str, Any]:
    # Preserve ValueError for workflow objects without masking list field TypeErrors.
    try:
        return _require_dict(value, field)
    except TypeError as error:
        raise ValueError(str(error)) from error


def build_workflows(
    raw_workflows: object, domains: dict[str, str]
) -> dict[str, dict[str, Any]]:
    """Validate domain-specific local workflow definitions."""
    workflows = _workflow_dict(raw_workflows, "workflows")
    _workflow_dict(domains, "domains")

    normalized: dict[str, dict[str, Any]] = {}
    for raw_domain, value in workflows.items():
        domain_id = _require_slug(raw_domain, "workflows 键")
        if domain_id not in domains:
            raise ValueError(f"workflows 引用了未声明的领域: {domain_id}")
        raw_wf = _workflow_dict(value, f"workflows[{domain_id}]")
        _check_keys(
            raw_wf,
            required=_WORKFLOW_REQUIRED_KEYS,
            allowed=_WORKFLOW_ALLOWED_KEYS,
            label=f"workflows[{domain_id}]",
        )
        summary = _require_line(raw_wf["summary"], f"workflows[{domain_id}].summary")
        stages = _dedupe_lines(raw_wf["stages"], f"workflows[{domain_id}].stages")
        if not stages:
            raise ValueError(f"workflows[{domain_id}].stages 至少需要一个步骤")
        wf: dict[str, Any] = {"summary": summary, "stages": stages}
        for field in _WORKFLOW_LIST_FIELDS:
            wf[field] = (
                _dedupe_lines(raw_wf[field], f"workflows[{domain_id}].{field}")
                if field in raw_wf
                else []
            )
        normalized[domain_id] = wf
    return {key: normalized[key] for key in sorted(normalized)}


def render_workflow_md(cfg: dict[str, Any]) -> str:
    """Render a concise local Markdown handbook for Orca/Codex sessions."""
    org = cfg.get("organization", {})
    domains = cfg.get("domains", {})
    workflows = cfg.get("workflows", {})
    roles = org.get("roles", [])
    domain_roots = cfg.get("domain_roots", {})
    project_roots = cfg.get("project_roots", {})

    lines = ["# 我的本地工作流", ""]
    if org.get("goal"):
        lines.extend([f"**当前目标**：{org['goal']}", ""])
    lines.extend(
        [
            "本文件由 `Z_ROOT` 根据你的领域和确认方案生成，仅保存在本机，不进入 Git。",
            "在 Orca / Codex 等客户端打开项目目录后，Agent 会读取所属领域的工作流并核对进度。",
            "",
        ]
    )

    if workflows:
        lines.extend(["## 领域工作流", ""])
        for domain_id in sorted(workflows):
            wf = workflows[domain_id]
            label = domains.get(domain_id, domain_id)
            lines.extend([f"### {label} (`{domain_id}`)", "", wf["summary"], ""])
            if domain_id in domain_roots:
                lines.append(f"- **工作区入口**：`{domain_roots[domain_id]}`")
            lines.append("- **流程阶段**：" + " → ".join(wf["stages"]))
            for key, title in (
                ("inputs", "输入来源"),
                ("deliverables", "交付产物"),
                ("checks", "自查与验收"),
                ("boundaries", "确认边界"),
                ("skills", "参考技能"),
                ("tools", "声明工具"),
            ):
                items = wf.get(key) or []
                if items:
                    lines.append(f"- **{title}**：" + "；".join(items))
            lines.append("")

    if roles:
        lines.extend(["## 职责分工", ""])
        for role in roles:
            domain_label = domains.get(role["domain"], role["domain"])
            lines.append(
                f"- **{role['title']} (`{role['id']}` · {domain_label})**：{role['mission']}"
            )
        lines.append("")

    if project_roots:
        lines.extend(["## 已绑定项目目录", ""])
        for project_id in sorted(project_roots):
            lines.append(f"- `{project_id}` → `{project_roots[project_id]}`")
        lines.append("")

    lines.extend(
        [
            "## 常用协作约定",
            "",
            "- 推进项目前先确认当前目录匹配的项目标识和 `revision`。",
            "- 执行过程中按所属领域的流程阶段与自查项核对证据，区分完成、未测与阻塞。",
            "- 外发、付费、提交、删除、安装技能或修改全局配置前，须先取得用户确认。",
            "",
        ]
    )
    return "\n".join(lines)
