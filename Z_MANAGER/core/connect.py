"""Optional, reversible user instructions. Never edit a host's tool permissions."""

import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

from .routing import direct_path

CLIENTS = ("codex", "antigravity")
SKILL_REPO = "https://github.com/SongF0140/Z_SKILL.git"
_START = b"<!-- Z_ROOT:auto:begin "
_END = b"<!-- Z_ROOT:auto:end -->"
_YAML = b"---\ntrigger: always_on\n---\n\n"


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _location(client):
    if client == "codex":
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        return home / "AGENTS.md"
    if client == "antigravity":
        return Path.home() / ".gemini/config/rules/z-root.md"
    raise ValueError("未知客户端")


def _read(path):
    # Check the entire existing prefix before creating or reading anything.
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("需要绝对本机路径")
    try:
        direct_path(path)
    except FileNotFoundError:
        return None
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1048576:
        raise ValueError(f"请核对指令文件或备份 {path}")
    return path.read_bytes()


def _instructions(root):
    entry = direct_path(root / "zroot.py")
    python = direct_path(Path(sys.executable).resolve())
    if any(re.search(r'["$%!&<>\x00-\x1f\x60]', p.as_posix()) for p in (entry, python)):
        raise ValueError("入口路径含特殊字符，无法安全生成命令")
    prefix = "& " if os.name == "nt" else ""
    base = f'{prefix}"{python.as_posix()}" -E -S -B -X utf8 "{entry.as_posix()}"'
    return (
        "## Z_ROOT 项目接续\n\n"
        "仅当用户要继续本机项目、查询或保存进度时，先在当前工程目录运行 "
        f"\x60{base} context\x60。保持原工作目录，不搜索父目录。"
        "只有唯一命中 project 且需要进度时，才在同一命令末尾追加 \x60--brief\x60。"
        "仅用该摘要作参考，不直接读写原档。domain 仅报告领域，unmatched 不关联项目，"
        "ambiguous 先确认，blocked 停止。普通聊天不调用。"
        "获准保存时才用同一入口将 context 替换为 "
        "\x60checkpoint --expect <刚读到的revision> --resume <实际进度> --next <下一步>\x60，"
        "冲突先重读。遵守客户端权限，不安装、不外发、不扩大授权。"
    )


def _updated(client, old, body, owner, remove):
    src = b"" if old is None else old
    src.decode("utf-8-sig")
    dedicated = client == "antigravity"
    eol = b"\n"
    if b"Z_ROOT:auto:" not in src:
        if dedicated and old is not None:
            raise ValueError("已有同名 Antigravity 规则，保留原文件")
        if remove:
            return old
        mode = b"new" if old is None else b"append"
        lead = _YAML if dedicated else src + (b"\n" if old is not None else b"")
        tail = b""
    else:
        if (
            src.count(b"Z_ROOT:auto:") != 2
            or src.count(_START) != 1
            or src.count(_END) != 1
        ):
            raise ValueError("接入标记异常，请先核对")
        lead, _, block = src.partition(_START)
        # Another client's protocol updater may convert its entire file to CRLF.
        if block.partition(b"\n")[0].endswith(b"\r"):
            eol = b"\r\n"
        header, _, rest = block.partition(b" -->" + eol)
        actual, end, tail = rest.partition(eol + _END + eol)
        actual = actual.replace(b"\r\n", b"\n")
        mode = header.split(b" ")[0]
        if (
            not end
            or mode not in (b"new", b"append")
            or header != mode + b" " + owner + b" " + _hash(actual).encode()
        ):
            raise ValueError("其他副本或接入内容发生变化，保留现有设置")
        if dedicated and (
            lead.replace(b"\r\n", b"\n") != _YAML or tail or mode != b"new"
        ):
            raise ValueError("独立规则已变化")
        if mode == b"append" and not lead.endswith(eol):
            raise ValueError("接入段边界已变化")
        if remove:
            if dedicated or (mode == b"new" and not lead and not tail):
                return None
            return (lead[: -len(eol)] if mode == b"append" else lead) + tail
    header = mode + b" " + owner + b" " + _hash(body).encode()
    block = _START + header + b" -->\n" + body + b"\n" + _END + b"\n"
    return lead + block.replace(b"\n", eol) + tail


def _replace(path, old, new):
    if _read(path) != old:
        raise ValueError(f"写入前内容变化 {path}")
    if new is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    direct_path(path.parent)
    if old is None:
        with path.open("xb") as f:
            f.write(new)
        return
    fd, name = tempfile.mkstemp(dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(new)
        if _read(path) != old:
            raise ValueError("文件已变化，停止替换")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def connect(root, clients, *, remove=False, confirm=None):
    if not clients or len(set(clients)) != len(clients):
        raise ValueError("请逐项指定不同客户端")
    root = direct_path(root)
    owner = _hash(root.as_posix().encode()).encode()
    instructions = _instructions(root)
    summary = {
        "operation": "remove" if remove else "install",
        "entry": str(root / "zroot.py"),
        "instructions": None if remove else instructions,
        "clients": [],
    }
    changes = []
    for client in sorted(clients):
        path = _location(client)
        if (
            client == "codex"
            and not remove
            and (_read(path.with_name("AGENTS.override.md")) or b"").strip()
        ):
            raise ValueError("已有生效的 AGENTS.override.md，保留现有优先级")
        old = _read(path)
        new = _updated(client, old, instructions.encode(), owner, remove)
        backup = None
        if old != new:
            if old is not None:
                backup = (
                    path.parent
                    / ".z-root-backups"
                    / (path.name + "." + _hash(old) + ".bak")
                )
                if _read(backup) not in (None, old):
                    raise ValueError("原有备份不一致")
            changes.append((path, old, new, backup))
        summary["clients"].append(
            {
                "client": client,
                "path": str(path),
                "changed": old != new,
                "backup": str(backup) if backup else None,
                "before": _hash(old) if old is not None else None,
                "after": _hash(new) if new is not None else None,
            }
        )
    digest = _hash(json.dumps(summary, sort_keys=True).encode())
    if confirm is None:
        return {**summary, "confirm": digest}
    if digest != confirm:
        raise ValueError("接入计划已变化，请重新预览")
    done = []
    try:
        for path, old, new, backup in changes:
            if backup and _read(backup) is None:
                _replace(backup, None, old)
            if backup and _read(backup) != old:
                raise ValueError("请核对原文件备份")
            _replace(path, old, new)
            done.append((path, old, new))
            if _read(path) != new:
                raise ValueError("接入指令回读失败")
    except (OSError, ValueError) as error:
        missed = []
        for path, old, new in reversed(done):
            try:
                _replace(path, new, old)
            except (OSError, ValueError):
                missed.append(str(path))
        if missed:
            raise ValueError("回退时发现变化，请核对 " + "、".join(missed)) from error
        raise
    return {**summary, "applied": True}


def skill_hint(root):
    """Only inspect the local entry. Never follow a user's existing junction."""
    path = root / "Z_SKILL"
    try:
        info = path.lstat()
    except FileNotFoundError:
        state = "missing"
    else:
        if (
            stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            state = "linked"
        elif stat.S_ISDIR(info.st_mode):
            state = "existing" if next(path.iterdir(), None) else "empty"
        else:
            state = "occupied"
    hints = {
        "linked": "保留现有联接和外部源库，不跟随、迁移或重复克隆。",
        "existing": "核对并复用本总根内的 Z_SKILL，不覆盖或重复克隆。",
        "occupied": "入口被占用，保留原件并跳过。",
    }
    return {
        "state": state,
        "optional": True,
        "target": "Z_SKILL",
        "instructions": ".agents/skills/z-skill/SKILL.md",
        "repository": SKILL_REPO,
        "clone_after_approval": ["git", "clone", SKILL_REPO, "Z_SKILL"]
        if state in ("missing", "empty")
        else None,
        "next": hints.get(
            state,
            "询问是否接入 SongF0140 的技能库。获准后从当前总根克隆到 Z_SKILL 子目录。可跳过，安装另行确认。",
        ),
    }
