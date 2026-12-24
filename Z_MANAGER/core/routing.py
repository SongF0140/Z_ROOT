from __future__ import annotations

import os
import re
import stat
from collections import deque
from collections.abc import Mapping
from pathlib import Path

from Z_MANAGER.core.desk import line, slug

_MEMORY_NAME = "z_memory"
_MAX_SYMLINK_HOPS = 40
_URL_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]+:")
_WINDOWS_INVALID_CHARS = set('<>:"|?*')


def _result(
    kind: str,
    item_id: str | None = None,
    candidates: list[str] | None = None,
) -> dict[str, object]:
    return {
        "kind": kind,
        "id": item_id,
        "candidates": candidates if candidates is not None else [],
    }


def _is_unc_or_device(text: str) -> bool:
    return text.startswith(("\\\\", "//", "\\/", "/\\"))


def _is_resolved_unc(text: str) -> bool:
    if text.startswith("\\\\?\\UNC\\"):
        return True
    if os.name == "nt" and text.startswith("\\\\?\\"):
        return False
    return _is_unc_or_device(text)


def _has_windows_drive_prefix(text: str) -> bool:
    return len(text) >= 2 and text[0].isascii() and text[0].isalpha() and text[1] == ":"


def _clean_path_text(raw: str) -> str | None:
    try:
        text = line(raw)
    except (TypeError, ValueError):
        return None
    if _is_unc_or_device(text):
        return None
    if _URL_SCHEME_RE.match(text):
        return None
    if _has_windows_drive_prefix(text):
        if len(text) < 3 or text[2] not in ("/", "\\"):
            return None
        if os.name != "nt":
            return None
        if any(ch in _WINDOWS_INVALID_CHARS for ch in text[2:]):
            return None
        return text
    if os.name == "nt":
        if text[0] in ("/", "\\"):
            return None
        if any(ch in _WINDOWS_INVALID_CHARS for ch in text):
            return None
    return text


def _coerce_path_text(value: object) -> str | None:
    if isinstance(value, str):
        return _clean_path_text(value)
    if isinstance(value, Path):
        return _clean_path_text(str(value))
    return None


def _is_memory_name(part: str) -> bool:
    normalized = part.rstrip(" .") if os.name == "nt" else part
    return normalized.casefold() == _MEMORY_NAME


def _raw_has_memory_segment(text: str) -> bool:
    for part in re.split(r"[/\\]+", text):
        if _is_memory_name(part):
            return True
    return False


def _has_memory_segment(parts: tuple[str, ...]) -> bool:
    return any(_is_memory_name(part) for part in parts)


def _normalize_readlink_target(target: str) -> str:
    if os.name == "nt":
        if target.startswith("\\\\?\\UNC\\"):
            return "\\\\" + target[8:]
        if target.startswith(("\\\\?\\", "\\??\\")):
            return target[4:]
    return target


def _touches_memory_via_links(path: Path) -> bool:
    parts = path.parts
    if not parts:
        return False
    current = Path(parts[0])
    queue: deque[str] = deque(parts[1:])
    hops = 0
    while queue:
        part = queue.popleft()
        if not part or part == ".":
            continue
        if _is_memory_name(part):
            return True
        if part == "..":
            current = current.parent
            continue
        nxt = current / part
        try:
            info = nxt.lstat()
            is_link = stat.S_ISLNK(info.st_mode) or (
                getattr(info, "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT
            )
        except OSError:
            is_link = False
        if is_link:
            hops += 1
            if hops > _MAX_SYMLINK_HOPS:
                return True
            try:
                raw_target = os.readlink(nxt)
            except OSError:
                return True
            target = _normalize_readlink_target(raw_target)
            if _raw_has_memory_segment(target):
                return True
            if _is_unc_or_device(target):
                return True
            target_path = Path(target)
            target_parts = target_path.parts
            if not target_parts:
                current = nxt
                continue
            if target_path.is_absolute():
                current = Path(target_parts[0])
                for item in reversed(target_parts[1:]):
                    queue.appendleft(item)
            else:
                for item in reversed(target_parts):
                    queue.appendleft(item)
        else:
            current = nxt
    return False


def direct_path(path: Path) -> Path:
    """Check registered roots and profile files without following link targets."""
    if not path.is_absolute() or _clean_path_text(str(path)) is None:
        raise ValueError("需要本机路径")
    if os.name == "nt":
        import ctypes

        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 5, 6):
            raise ValueError("不能登记远程驱动器")
    if _raw_has_memory_segment(str(path)):
        raise ValueError("禁止访问记忆区")
    current = Path(path.anchor)
    for part in path.parts[1:]:
        if part == "..":
            current = current.parent
            continue
        current = current / part
        info = current.lstat()
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError("请直接登记实际路径，不能登记联接或符号链接")
    if current.resolve(strict=True) != current:
        raise ValueError("请核对登记的真实路径")
    return current


def _resolve_existing_dir(path: Path) -> Path | None:
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None
    if _is_resolved_unc(str(resolved)):
        return None
    try:
        if not resolved.is_dir():
            return None
    except OSError:
        return None
    return resolved


def _collect_memory_roots(root_resolved: Path) -> tuple[Path, ...]:
    roots: list[Path] = []
    seen: set[Path] = set()
    names = ("Z_MEMORY",) if os.name == "nt" else ("Z_MEMORY", "z_memory")
    for name in names:
        mem_path = root_resolved / name
        if mem_path not in seen:
            seen.add(mem_path)
            roots.append(mem_path)
        try:
            mem_resolved = mem_path.resolve(strict=False)
        except (OSError, RuntimeError, ValueError):
            continue
        if mem_resolved not in seen:
            seen.add(mem_resolved)
            roots.append(mem_resolved)
    return tuple(roots)


def _is_under_any(path: Path, bases: tuple[Path, ...]) -> bool:
    for base in bases:
        try:
            if path.is_relative_to(base):
                return True
        except (TypeError, ValueError):
            continue
    return False


def _is_memory_path(path: Path, memory_roots: tuple[Path, ...]) -> bool:
    return _has_memory_segment(path.parts) or _is_under_any(path, memory_roots)


def _resolve_mapping_entry(
    raw_id: object,
    raw_path: object,
    root_resolved: Path,
    memory_roots: tuple[Path, ...],
) -> tuple[str, Path] | None:
    if not isinstance(raw_id, str) or not isinstance(raw_path, str):
        return None
    try:
        item_id = slug(raw_id)
    except (TypeError, ValueError):
        return None
    text = _clean_path_text(raw_path)
    if text is None or _raw_has_memory_segment(text):
        return None
    candidate = Path(text)
    if not candidate.is_absolute():
        candidate = root_resolved / candidate
    if _touches_memory_via_links(candidate):
        return None
    resolved = _resolve_existing_dir(candidate)
    if resolved is None or _is_memory_path(resolved, memory_roots):
        return None
    return item_id, resolved


def _match_tier(
    cwd_resolved: Path,
    entries: object,
    root_resolved: Path,
    memory_roots: tuple[Path, ...],
    kind: str,
) -> dict[str, object] | None:
    if not isinstance(entries, Mapping):
        return None
    best_depth = -1
    best_ids: set[str] = set()
    for raw_id, raw_path in entries.items():
        parsed = _resolve_mapping_entry(raw_id, raw_path, root_resolved, memory_roots)
        if parsed is None:
            continue
        item_id, target = parsed
        try:
            is_match = cwd_resolved.is_relative_to(target)
        except (TypeError, ValueError):
            continue
        if not is_match:
            continue
        depth = len(target.parts)
        if depth > best_depth:
            best_depth = depth
            best_ids = {item_id}
        elif depth == best_depth:
            best_ids.add(item_id)
    if not best_ids:
        return None
    if len(best_ids) == 1:
        return _result(kind, next(iter(best_ids)))
    return _result("ambiguous", None, sorted(best_ids))


def resolve_context(
    root: Path,
    cwd: Path,
    projects: dict[str, str],
    workspaces: dict[str, str],
) -> dict[str, object]:
    cwd_text = _coerce_path_text(cwd)
    if cwd_text is None:
        return _result("unmatched")
    if _raw_has_memory_segment(cwd_text):
        return _result("blocked")

    root_resolved: Path | None = None
    memory_roots: tuple[Path, ...] = ()
    root_text = _coerce_path_text(root)
    if root_text is not None:
        root_path = Path(root_text)
        if (
            root_path.is_absolute()
            and not _raw_has_memory_segment(root_text)
            and not _touches_memory_via_links(root_path)
        ):
            resolved_root = _resolve_existing_dir(root_path)
            if resolved_root is not None and not _has_memory_segment(
                resolved_root.parts
            ):
                root_resolved = resolved_root
                memory_roots = _collect_memory_roots(resolved_root)

    cwd_path = Path(cwd_text)
    if not cwd_path.is_absolute():
        return _result("unmatched")

    if _touches_memory_via_links(cwd_path):
        return _result("blocked")

    cwd_resolved = _resolve_existing_dir(cwd_path)
    if cwd_resolved is None:
        try:
            cwd_loose = cwd_path.resolve(strict=False)
        except (OSError, RuntimeError, ValueError):
            return _result("unmatched")
        if _is_memory_path(cwd_loose, memory_roots):
            return _result("blocked")
        return _result("unmatched")

    if _is_memory_path(cwd_resolved, memory_roots):
        return _result("blocked")

    if root_resolved is None:
        return _result("unmatched")

    project_match = _match_tier(
        cwd_resolved, projects, root_resolved, memory_roots, "project"
    )
    if project_match is not None:
        return project_match

    domain_match = _match_tier(
        cwd_resolved, workspaces, root_resolved, memory_roots, "domain"
    )
    if domain_match is not None:
        return domain_match

    return _result("unmatched")
