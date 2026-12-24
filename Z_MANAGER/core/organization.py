from __future__ import annotations

from typing import Any

from Z_MANAGER.core import desk

__all__ = ["build_organization"]

_VERSION = 1
_GENERAL_DOMAIN = "general"
_LEAD_ID = "lead"
_REVIEW_ID = "review"
_MAX_SLUG_LEN = 48

_PROFILE_REQUIRED_KEYS = frozenset({"goal", "domains"})
_PROFILE_ALLOWED_KEYS = frozenset({"goal", "domains", "roles"})
_ROLE_REQUIRED_KEYS = frozenset({"id", "title", "mission", "domain"})
_ROLE_ALLOWED_KEYS = frozenset({"id", "title", "mission", "domain", "skills", "tools"})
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
    if not isinstance(profile, dict):
        raise TypeError("profile 必须为字典")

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
            if not isinstance(raw_role, dict):
                raise TypeError(f"roles[{idx}] 必须为字典")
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
