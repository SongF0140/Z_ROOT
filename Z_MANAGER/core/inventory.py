"""Read-only inventory of explicitly supplied local sources."""

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None

__all__ = ["inventory"]

_MAX_DEPTH = 16
_MAX_CHILDREN = 2048
_MAX_ENTRIES = 20000
_MAX_FILE = 8 << 20
_MAX_CONFIG = 1 << 20
_MAX_TOTAL = 128 << 20
_PRIVATE = re.compile(
    r"(?:^|[-_.])(?:credentials?|secrets?|passwords?|tokens?|api[-_]?keys?|"
    r"private[-_]?keys?|id_(?:rsa|ed25519|dsa|ecdsa)|env|netrc|passwd)(?:$|[-_.])"
    r"|^(?:auth|oauth|keychain)\.(?:json|toml|ya?ml|ini)$"
    r"|\.(?:pem|key|pfx|p12|kdbx)$|^(?:sk[-_]|gh[pousr]_|github_pat_|AKIA|xox[baprs]-)",
    re.IGNORECASE,
)
_CREDENTIAL = re.compile(
    rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"
    rb"|\b(?:sk-[\w-]{16,}|gh[pousr]_\w{20,}|AKIA[A-Z0-9]{16})"
    rb"|\b(?:api[_-]?key|access[_-]?token|client[_-]?secret|password|token)"
    rb"""["']?\s*[:=]\s*["']?[^\s"'$]{4,}""",
    re.IGNORECASE,
)
_SKIPPED = "部分技能来源不可用或已跳过，盘点不完整。"
_CONFIG_ERROR = "部分 MCP 配置不可用或格式有误，盘点不完整。"


class _Incomplete(Exception):
    """Never include input data or exception text in the report."""


@dataclass
class _Budget:
    entries: int = _MAX_ENTRIES
    remaining: int = _MAX_TOTAL

    def visit(self):
        if self.entries <= 0:
            raise _Incomplete
        self.entries -= 1


def _safe_name(name):
    return (
        isinstance(name, str)
        and re.fullmatch(r"[^\W_][\w.-]{0,79}", name)
        and ".." not in name
        and not name.endswith(".")
        and name.casefold() != "z_memory"
        and not _PRIVATE.search(name)
    )


def _inspect(path, *, ancestor=False, config=False):
    name = path.name
    if name.casefold().rstrip(" .") in {"z_memory", ".git"}:
        raise _Incomplete
    hidden = name.startswith(".") and not (config and name.casefold() == ".mcp.json")
    if not ancestor and (hidden or _PRIVATE.search(name)):
        raise _Incomplete
    info = path.lstat()
    flags = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or flags & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise _Incomplete
    if not ancestor and flags & stat.FILE_ATTRIBUTE_HIDDEN:
        raise _Incomplete
    return info


def _local(path):
    # Do not resolve or normalize away a parent traversal before checking it.
    if ".." in path.parts or str(path).startswith(("//", "\\\\")):
        raise _Incomplete
    if os.name == "nt":
        import ctypes

        if path.anchor and not path.is_absolute():
            raise _Incomplete
        path = path.absolute()
        if (
            not re.fullmatch("[a-zA-Z]:", path.drive)
            or any(":" in part or part.endswith((" ", ".")) for part in path.parts[1:])
            or (
                os.path.isreserved(path)
                if hasattr(os.path, "isreserved")
                else path.is_reserved()
            )
            or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 5, 6)
        ):
            raise _Incomplete
    else:
        path = path.absolute()
    if not path.name or len(path.parts) > 128:
        raise _Incomplete
    # Explicit client locations may be below a dot-directory such as .codex.
    for parent in reversed(path.parents):
        if not stat.S_ISDIR(_inspect(parent, ancestor=True).st_mode):
            raise _Incomplete
    return path


def _children(path, budget):
    names = []
    with os.scandir(path) as entries:
        for item in entries:
            budget.visit()
            if len(names) >= _MAX_CHILDREN:
                raise _Incomplete
            names.append(item.name)
    return sorted(names)


def _read(path, info, limit, budget):
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink > 1
        or not 0 <= info.st_size <= min(limit, budget.remaining)
    ):
        raise _Incomplete
    budget.remaining -= info.st_size
    with path.open("rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise _Incomplete
        data = stream.read(info.st_size + 1)
        end = os.fstat(stream.fileno())
    if len(data) != info.st_size or end.st_mtime_ns != info.st_mtime_ns:
        raise _Incomplete
    return data


def _digest(root, budget):
    digest = hashlib.sha256()

    def walk(directory, depth, before):
        if depth > _MAX_DEPTH:
            raise _Incomplete
        names = _children(directory, budget)
        if depth == 0 and "SKILL.md" not in names:
            raise _Incomplete
        for name in names:
            child = directory / name
            info = _inspect(child)
            is_dir = stat.S_ISDIR(info.st_mode)
            relative = child.relative_to(root).as_posix().encode("utf-8")
            # Frame names and bytes separately so boundaries cannot be ambiguous.
            digest.update(b"D" if is_dir else b"F")
            digest.update(len(relative).to_bytes(4, "big"))
            digest.update(relative)
            if is_dir:
                walk(child, depth + 1, info)
            else:
                data = _read(child, info, _MAX_FILE, budget)
                if _CREDENTIAL.search(data):
                    raise _Incomplete
                digest.update(len(data).to_bytes(8, "big"))
                digest.update(data)

        after = _inspect(directory)
        if (
            not os.path.samestat(before, after)
            or before.st_mtime_ns != after.st_mtime_ns
        ):
            raise _Incomplete

    walk(root, 0, _inspect(root))
    return digest.hexdigest()


def _skills(root, client, budget, warnings):
    root = _local(root)
    if not stat.S_ISDIR(_inspect(root).st_mode):
        raise _Incomplete
    for name in _children(root, budget):
        if not _safe_name(name):
            warnings.add(_SKIPPED)
            continue
        folder = root / name
        identity = None
        try:
            info = _inspect(folder)
            if not stat.S_ISDIR(info.st_mode):
                continue
            try:
                marker = _inspect(folder / "SKILL.md")
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(marker.st_mode):
                raise _Incomplete
            identity = (info.st_dev, info.st_ino) if info.st_ino else folder
            sha = _digest(folder, budget)
        except (OSError, ValueError, _Incomplete):
            warnings.add(_SKIPPED)
            sha = None
        yield identity, {"name": name, "client": client, "sha256": sha}


def _servers(path, budget, warnings):
    path = _local(path)
    suffix = path.suffix.lower()
    if suffix not in {".json", ".toml"}:
        raise _Incomplete
    if suffix == ".toml" and tomllib is None:
        warnings.add("当前 Python 缺少 tomllib，已跳过 TOML 配置。")
        return set()
    raw = _read(path, _inspect(path, config=True), _MAX_CONFIG, budget).decode(
        "utf-8-sig"
    )
    if suffix == ".json":
        document = json.loads(raw)
        keys = ("mcpServers", "mcp_servers")
    else:
        document = tomllib.loads(raw)
        keys = ("mcp_servers",)
    if not isinstance(document, dict):
        raise _Incomplete
    names = set()
    for key in keys:
        servers = document.get(key, {})
        if not isinstance(servers, dict):
            raise _Incomplete
        for name, definition in servers.items():
            budget.visit()
            if _safe_name(name) and isinstance(definition, dict):
                names.add(name)
            else:
                warnings.add(_CONFIG_ERROR)
    return names


def inventory(skill_roots: dict[str, Path], mcp_configs: dict[str, Path]) -> dict:
    """Inventory named sources without running, copying or modifying them."""
    budget = _Budget()
    groups = {}
    mcp = []
    warnings = set()
    for client, root in sorted(skill_roots.items()):
        try:
            if not _safe_name(client):
                raise _Incomplete
            for identity, row in _skills(root, client, budget, warnings):
                groups.setdefault(row["name"], []).append((identity, row))
        except (OSError, ValueError, _Incomplete):
            warnings.add(_SKIPPED)

    skills = []
    for name in sorted(groups):
        rows = groups[name]
        hashes = {row["sha256"] for _, row in rows}
        locations = {identity for identity, _ in rows}
        if None in hashes:
            state = "incomplete"
        elif len(hashes) > 1:
            state = "conflict"
        elif len(locations) > 1:
            state = "duplicate"
        else:
            state = "single"
        for _, row in rows:
            row["state"] = state
            skills.append(row)

    for client, path in sorted(mcp_configs.items()):
        try:
            if not _safe_name(client):
                raise _Incomplete
            for name in _servers(path, budget, warnings):
                mcp.append({"name": name, "client": client, "state": "declared"})
        except (OSError, ValueError, RecursionError, OverflowError, _Incomplete):
            warnings.add(_CONFIG_ERROR)
    mcp.sort(key=lambda row: (row["name"], row["client"]))
    return {"skills": skills, "mcp": mcp, "warnings": sorted(warnings)}
