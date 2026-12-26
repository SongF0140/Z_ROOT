"""Preview additive organization and workflow changes, then write only confirmed local files."""

import copy
import hashlib
import json
import os
import stat
from dataclasses import dataclass

from .desk import LIBRARIES, SAMPLE, Desk, dump, line, put, read_json, slug
from .organization import build_organization, build_workflows, render_workflow_md
from .routing import direct_path, resolve_context


def _digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def _pairs(items, allowed, required=()):
    if not isinstance(items, dict):
        raise TypeError("需要 JSON 对象")
    if set(items) - set(allowed) or set(required) - set(items):
        raise ValueError(
            "请检查字段，允许 " + ", ".join(allowed) + "，必填 " + ", ".join(required)
        )
    return items


def _add(mapping, key, value):
    if key in mapping and mapping[key] != value:
        raise ValueError(f"现有登记冲突，请先核对 {key}")
    mapping[key] = value


def _real_directory(root, text):
    # Use the same privacy and path rules at registration and at lookup.
    text = line(text)
    path = direct_path(root / text)
    answer = resolve_context(root, path, {"item": text}, {})
    if answer["kind"] != "project":
        raise ValueError("请提供存在且可访问的本地目录，不能使用隐私区或远程路径")
    return text


def _merge_org(cfg, profile):
    spec = {k: profile[k] for k in ("goal", "domains", "roles") if k in profile}
    spec.setdefault("domains", {"general": cfg["domains"]["general"]})
    org = build_organization(spec)
    for key, label in org.pop("domains").items():
        _add(cfg["domains"], key, label)
    # Role definitions are intentions, not grants. Never replace a previous decision.
    if "organization" in cfg:
        previous = cfg["organization"]
        if previous["goal"] != org["goal"] or previous["version"] != org["version"]:
            raise ValueError("已有组织目标或版本不同，请先核对")
        roles = {r["id"]: r for r in previous["roles"]}
        if len(roles) != len(previous["roles"]):
            raise ValueError("现有角色标识重复，请先核对")
        for role in org["roles"]:
            _add(roles, role["id"], role)
        previous["roles"] = list(roles.values())
    else:
        cfg["organization"] = org
    if "workflows" in profile:
        validated = build_workflows(profile["workflows"], cfg["domains"])
        existing = cfg.setdefault("workflows", {})
        if not isinstance(existing, dict):
            raise ValueError("现有 workflows 配置格式无效")
        for domain_id, wf in validated.items():
            _add(existing, domain_id, wf)
        cfg["workflows"] = {key: existing[key] for key in sorted(existing)}


@dataclass
class Proposal:
    desk: Desk
    before: str | None
    config: dict
    additions: dict
    directories: list
    workflow_text: str | None
    workflow_before: str | None
    preview: dict

    def apply(self, digest):
        if self.preview["confirm"] != digest:
            raise ValueError("计划摘要不符，先重新预览")
        desk = self.desk
        created = []
        workflow_written = False
        try:
            for path in self.directories:
                path.mkdir(exist_ok=True)
            for key, data in self.additions.items():
                path = desk.record_file(key)
                put(path, data, create=True)
                created.append((path, data))
            if _previous(desk) != self.before:
                raise ValueError("配置已变化，请重新预览")
            if self.workflow_text is not None:
                wf_path = desk.workflow_file
                current = (
                    wf_path.read_text("utf8")
                    if wf_path.is_file() and not wf_path.is_symlink()
                    else None
                )
                if current != self.workflow_before:
                    raise ValueError("WORKFLOW.md 已变化，请重新预览")
                put(wf_path, self.workflow_text)
                workflow_written = True
            if self.config != desk.config or self.before is None:
                put(desk.config_file, dump(self.config), create=self.before is None)
        except (OSError, ValueError):
            # Recover only files created/written by this invocation, never remove user directories.
            if (
                workflow_written
                and desk.workflow_file.is_file()
                and not desk.workflow_file.is_symlink()
                and desk.workflow_file.read_text("utf8") == self.workflow_text
            ):
                if self.workflow_before is None:
                    desk.workflow_file.unlink()
                else:
                    put(desk.workflow_file, self.workflow_before)
            for path, text in created:
                if (
                    path.is_file()
                    and not path.is_symlink()
                    and path.read_text("utf8") == text
                ):
                    path.unlink()
            raise


def _previous(desk):
    path = desk.local("Z_MANAGER/local.json")
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def proposal(root, profile):
    _pairs(
        profile,
        ("goal", "domains", "roles", "workflows", "workspaces", "projects"),
        ("goal",),
    )
    desk = Desk(root)
    before = _previous(desk)
    cfg = copy.deepcopy(desk.config)
    _merge_org(cfg, profile)
    new_projects = {}
    spaces = profile.get("workspaces", {})
    projects = profile.get("projects", [])
    if not isinstance(spaces, dict) or not isinstance(projects, list):
        raise TypeError("workspaces 需要对象，projects 需要数组")
    bindings = cfg.setdefault("project_roots", {})
    domain_roots = cfg.setdefault("domain_roots", {})
    for key, target in spaces.items():
        if slug(key) not in cfg["domains"]:
            raise ValueError(f"未声明的工作区领域 {key}")
        directory = _real_directory(desk.root, target)
        _add(domain_roots, key, directory)
        cfg["workspaces"].setdefault(key, directory)
    seen = set()
    for item in projects:
        required = ("id", "domain", "title", "root")
        _pairs(item, (*required, "next"), required)
        key = slug(item["id"])
        if "next" in item:
            line(item["next"])
        title = line(item["title"])
        domain = slug(item["domain"])
        if key == SAMPLE or key in seen or domain not in cfg["domains"]:
            raise ValueError(f"项目重复、保留或领域未登记 {key}")
        seen.add(key)
        directory = _real_directory(desk.root, item["root"])
        _add(bindings, key, directory)
        path = desk.record_file(key)
        if key in cfg["projects"]:
            current = read_json(path)
            if current["title"] != title or current["domain"] != domain:
                raise ValueError(f"该标识已有其他项目 {key}")
            continue
        if os.path.lexists(path):
            raise ValueError(f"未纳管的同名档案 {key}")
        data = read_json(desk.local("templates/project.json"))
        data.update(
            title=title,
            domain=domain,
            source=directory,
            next=line(item.get("next", data["next"])),
        )
        new_projects[key] = dump(data)
        cfg["projects"].append(key)
    missing = []
    for name in LIBRARIES:
        path = desk.root / name
        if not os.path.lexists(path):
            missing.append(path)
        elif name in {"Z_MEMORY", "Z_SKILL"}:
            if not path.is_dir():
                raise ValueError(f"入口被文件占用 {name}")
        elif path.resolve() != path or not stat.S_ISDIR(path.lstat().st_mode):
            raise ValueError(f"本地目录异常 {name}")
    workflow_path = desk.workflow_file
    workflow_before = (
        workflow_path.read_text("utf8") if workflow_path.exists() else None
    )
    rendered_workflow = render_workflow_md(cfg) if cfg.get("workflows") else None
    workflow_changed = (
        rendered_workflow is not None and rendered_workflow != workflow_before
    )
    config_changed = before is None or desk.config != cfg
    writes = [
        desk.record_file(key).relative_to(desk.root).as_posix() for key in new_projects
    ]
    if workflow_changed:
        writes.append(workflow_path.relative_to(desk.root).as_posix())
    if config_changed:
        writes.append(desk.config_file.relative_to(desk.root).as_posix())
    preview = {
        "organization": cfg["organization"],
        "domains": cfg["domains"],
        "workflows": cfg.get("workflows", {}),
        "workspaces": spaces,
        "projects": projects,
        "new_directories": [p.name for p in missing],
        "new_records": list(new_projects),
        "config_changed": config_changed,
        "writes": writes,
    }
    canonical = json.dumps(
        [
            str(desk.root),
            before,
            workflow_before,
            rendered_workflow,
            preview,
            cfg,
            new_projects,
        ],
        ensure_ascii=False,
        sort_keys=True,
    )
    preview["confirm"] = _digest(canonical)
    return Proposal(
        desk,
        before,
        cfg,
        new_projects,
        missing,
        rendered_workflow if workflow_changed else None,
        workflow_before,
        preview,
    )
