"""Agent entry point for Orca, Codex, Claude Code, and Antigravity. No web UI."""

import argparse
import hashlib
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

sys.dont_write_bytecode = True

from Z_MANAGER.core.connect import CLIENTS, connect, skill_hint
from Z_MANAGER.core.desk import SAMPLE, Desk, dump, line, pair, put, read_json, slug
from Z_MANAGER.core.inventory import inventory
from Z_MANAGER.core.routing import direct_path, resolve_context
from Z_MANAGER.core.setup import proposal

ROOT = Path(__file__).resolve().parent


def arguments():
    parser = argparse.ArgumentParser(description="Z_ROOT · 面向 Agent 的个人本地工作流")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("guide", help="首次引导或已建工作流的入口")
    sub.add_parser("client", help="生成供其他客户端按需使用的本机指引")
    link = sub.add_parser("connect", help="预览或确认用户级自动接入")
    link.add_argument("--client", choices=CLIENTS, action="append", required=True)
    link.add_argument("--remove", action="store_true", help="撤销当前副本的指引")
    link.add_argument("--confirm", help="核对预览并获得用户同意后使用")
    sub.add_parser("roles", help="查看本机组织目标和职责")
    wf = sub.add_parser("workflow", help="查看个人本地工作流")
    wf_scope = wf.add_mutually_exclusive_group()
    wf_scope.add_argument("--domain", help="只查看指定领域的工作流")
    wf_scope.add_argument("--cwd", type=Path, help="按当前目录定位所属领域工作流")
    for name, help_text in (("plan", "只读预览"), ("apply", "应用确认过的配置")):
        command = sub.add_parser(name, help=help_text)
        command.add_argument("profile", type=Path, help="本机需求 JSON")
        if name == "apply":
            command.add_argument("--confirm", required=True, help="上次预览的确认摘要")
    scan = sub.add_parser("inventory", help="只读检查指定的技能目录、MCP 配置")
    scan.add_argument("--skill", action="append", default=[], metavar="CLIENT=DIR")
    scan.add_argument("--mcp", action="append", default=[], metavar="CLIENT=FILE")
    for name, help_text in (
        ("context", "匹配当前目录"),
        ("checkpoint", "保存当前项目进度"),
    ):
        command = sub.add_parser(name, help=help_text)
        command.add_argument(
            "--cwd", type=Path, default=Path.cwd(), help="当前项目目录"
        )
        if name == "context":
            command.add_argument(
                "--brief", action="store_true", help="读取唯一命中的项目摘要与工作流"
            )
        else:
            command.add_argument("--expect", required=True, help="上次摘要的记录版本")
            command.add_argument("--resume", required=True, help="有证据的当前进度")
            command.add_argument("--next", required=True, help="下一步")
    return parser.parse_args()


@contextmanager
def writing(root):
    """Serialize cooperative CLI writes. Never break someone else's lock."""
    path = root / "Z_MANAGER" / ".organization.lock"
    if path.parent.resolve() != path.parent:
        raise ValueError("管理目录不能是联接")
    try:
        lock = path.open("x", encoding="utf8")
    except FileExistsError as e:
        raise ValueError("已有写入或上次操作中断，请先核对本机锁") from e
    try:
        with lock:
            lock.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def locations(args):
    sources = {}
    for value in args:
        client, raw = pair(value)
        slug(client)
        if client in sources:
            raise ValueError("请给每个来源分配不同的标识")
        if "://" in raw or raw.startswith(("//", "\\\\")):
            raise ValueError("来源须为本机路径")
        sources[client] = Path(raw)
    return sources


def capabilities(args, cfg):
    org = cfg.get("organization", {})
    workflows = cfg.get("workflows", {})
    if not args.skill and not args.mcp:
        raise ValueError("只盘点显式指定的来源，请提供 --skill 或 --mcp")
    report = inventory(locations(args.skill), locations(args.mcp))
    skills = {}
    for s in report["skills"]:
        skills.setdefault(s["name"], set()).add(s["state"])
    tools = {m["name"] for m in report["mcp"]}
    report["roles"] = [
        {
            "id": r["id"],
            "skills": {
                key: sorted(skills.get(key, {"not_found"})) for key in r["skills"]
            },
            "tools": {
                key: "declared" if key in tools else "not_found" for key in r["tools"]
            },
        }
        for r in org.get("roles", [])
        if r["skills"] or r["tools"]
    ]
    report["workflows"] = [
        {
            "domain": domain_id,
            "skills": {
                key: sorted(skills.get(key, {"not_found"}))
                for key in wf.get("skills", [])
            },
            "tools": {
                key: "declared" if key in tools else "not_found"
                for key in wf.get("tools", [])
            },
        }
        for domain_id, wf in sorted(workflows.items())
        if wf.get("skills") or wf.get("tools")
    ]
    return report


def revision(path):
    # Bind identical project contents to the specific record that was read.
    return hashlib.sha256(
        str(path).encode("utf8") + b"\0" + path.read_bytes()
    ).hexdigest()


def registered(root, mapping):
    """Never silently follow a redirected binding after the plan was applied."""
    result = {}
    for key, value in mapping.items():
        try:
            result[slug(key)] = str(direct_path(root / line(value)))
        except (FileNotFoundError, NotADirectoryError):
            continue
    return result


def match_cwd(desk, cwd):
    cfg = desk.config
    cwd = cwd.absolute()
    projects = registered(desk.root, cfg.get("project_roots", {}))
    # A project for the organization itself must not claim unrelated libraries.
    if "root_project" in cfg and cwd == desk.root:
        projects[slug(cfg["root_project"])] = str(desk.root)
    return resolve_context(
        desk.root,
        cwd,
        projects,
        registered(desk.root, cfg.get("domain_roots", {})),
    )


def workflow_view(args, desk):
    cfg = desk.config
    workflows = cfg.get("workflows", {})
    handbook = (
        desk.workflow_file.relative_to(desk.root).as_posix()
        if desk.workflow_file.exists()
        else None
    )
    if args.domain is not None:
        key = slug(args.domain)
        if key not in cfg["domains"]:
            raise ValueError(f"未登记的领域 {key}")
        return {
            "kind": "domain",
            "domain": key,
            "name": cfg["domains"][key],
            "workflow": workflows.get(key),
            "handbook": handbook,
        }
    if args.cwd is not None:
        answer = match_cwd(desk, args.cwd)
        if answer["kind"] == "domain":
            key = slug(answer["id"])
            return {
                **answer,
                "name": cfg["domains"][key],
                "workflow": workflows.get(key),
                "handbook": handbook,
            }
        if answer["kind"] == "project":
            key = slug(answer["id"])
            if key == SAMPLE or key not in cfg["projects"]:
                raise ValueError("项目根没有对应档案")
            data = read_json(desk.record_file(key))
            domain_id = slug(data["domain"])
            return {
                **answer,
                "domain": domain_id,
                "name": cfg["domains"][domain_id],
                "workflow": workflows.get(domain_id),
                "handbook": handbook,
            }
        return answer
    return {
        "goal": cfg.get("organization", {}).get("goal"),
        "domains": cfg["domains"],
        "workflows": workflows,
        "handbook": handbook,
    }


def resolve(args, desk):
    cfg = desk.config
    answer = match_cwd(desk, args.cwd)
    writing_progress = args.action == "checkpoint"
    if answer["kind"] != "project":
        if writing_progress:
            raise ValueError("未命中唯一项目，不能记录进度")
        return answer
    key = slug(answer["id"])
    if key == SAMPLE or key not in cfg["projects"]:
        raise ValueError("项目根没有对应档案")
    if not writing_progress and not args.brief:
        return answer
    path = desk.record_file(key)
    if (
        not path.is_relative_to(desk.root / "Z_PROJECTS" / "records")
        or path.stat().st_nlink != 1
    ):
        raise ValueError("拒绝访问非独立的项目档案")
    before = revision(path)
    if not writing_progress:
        data = read_json(path)
        answer["brief"] = desk.brief(key)
        if revision(path) != before:
            raise ValueError("档案在读取期间变化，请重试")
        answer["revision"] = before
        wf = cfg.get("workflows", {}).get(data.get("domain"))
        if isinstance(wf, dict):
            answer["workflow"] = wf
        return answer
    if before != args.expect:
        raise ValueError("进度已变化，请重新读取交接摘要")
    data = read_json(path)
    data.update(resume=line(args.resume), next=line(args.next))
    desk.record(key, data)
    if revision(path) != before:
        raise ValueError("档案已变化，未写入")
    put(path, dump(data))
    return {"id": key, "revision": revision(path)}


def profile(path):
    source = direct_path(path.absolute())
    if (
        source.suffix.casefold() != ".json"
        or not source.is_file()
        or source.stat().st_size > 1048576
    ):
        raise ValueError("请选择小于等于 1 MiB 的 JSON 需求文件")
    return read_json(source)


def dispatch(args):
    if args.action == "connect":
        if args.confirm is None:
            return connect(ROOT, args.client, remove=args.remove)
        with writing(ROOT):
            return connect(ROOT, args.client, remove=args.remove, confirm=args.confirm)
    if args.action == "plan":
        return proposal(ROOT, profile(args.profile)).preview
    if args.action == "apply":
        with writing(ROOT):
            plan = proposal(ROOT, profile(args.profile))
            plan.apply(args.confirm)
            return {"applied": True, "new_records": plan.preview["new_records"]}
    if args.action == "checkpoint":
        with writing(ROOT):
            return resolve(args, Desk(ROOT))
    if args.action == "client":
        source = direct_path(ROOT / "templates" / "client.md")
        snippets = [
            row[2:]
            for row in source.read_text("utf8").splitlines()
            if row.startswith("> ")
        ]
        if len(snippets) != 1 or "<Z_ROOT 绝对目录>" not in snippets[0]:
            raise ValueError("请核对 templates/client.md 中的接入指引")
        snippet = snippets[0]
        return {"instructions": snippet.replace("<Z_ROOT 绝对目录>", ROOT.as_posix())}
    desk = Desk(ROOT)
    org = desk.config.get("organization", {})
    if args.action == "guide":
        has_workflows = bool(desk.config.get("workflows"))
        return {
            "initialized": bool(org),
            "workflows_configured": has_workflows,
            "z_skill": skill_hint(ROOT),
            "prompt": (
                "你想接着推进哪个项目或领域？"
                if org
                else "先说说你平时做什么领域、最近最想完成什么，以及愿意让我只读查看哪些目录？"
            ),
            "instructions": "AGENTS.md",
            "example": "examples/organization.json",
        }
    if args.action == "roles":
        if not org:
            raise ValueError("尚未创建组织，请从 guide 开始")
        return org
    if args.action == "workflow":
        return workflow_view(args, desk)
    if args.action == "inventory":
        return capabilities(args, desk.config)
    return resolve(args, desk)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        print(dump(dispatch(arguments())), end="")
    except (
        ValueError,
        TypeError,
        OSError,
        KeyError,
        RuntimeError,
        AttributeError,
    ) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1) from None
