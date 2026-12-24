"""Build a portable Z_ROOT distribution from the explicit allowlist."""

import os
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    ".gitignore",
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    ".agents/skills/z-root/SKILL.md",
    ".agents/skills/z-skill/SKILL.md",
    "zroot.py",
    "Z_MANAGER/core/desk.py",
    "Z_MANAGER/core/connect.py",
    "Z_MANAGER/core/organization.py",
    "Z_MANAGER/core/inventory.py",
    "Z_MANAGER/core/routing.py",
    "Z_MANAGER/core/setup.py",
    "Z_MANAGER/core/domains.json",
    "templates/project.json",
    "templates/result.json",
    "templates/agent.md",
    "templates/client.md",
    "templates/note.md",
    "examples/organization.json",
    "examples/field-notes/project.json",
    "examples/field-notes/route.md",
    "examples/field-notes/observations.md",
    "tools/pack.py",
    "specs/requirements/R-004-agent-first.md",
    "specs/requirements/R-005-global.md",
    "tests/test_agent.py",
    "tests/test_connect.py",
    "tests/test_inventory.py",
    "tests/test_organization.py",
    "tests/test_routing.py",
)


def build():
    payload = {}
    for name in FILES:
        src = ROOT / name
        if src.resolve() != src or not src.is_file() or src.is_symlink():
            raise ValueError(f"Missing or linked release file: {name}")
        payload[name] = src.read_bytes()
    target = ROOT / "Z_MANAGER/releases/Z_ROOT.zip"
    if target.resolve() != target or target.is_symlink():
        raise ValueError("Unexpected output path")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent)
    try:
        os.close(fd)
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as out:
            for name, content in payload.items():
                info = zipfile.ZipInfo("Z_ROOT/" + name)
                out.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(tmp) as check:
            if check.testzip() or len(check.namelist()) != len(FILES):
                raise ValueError("Bad archive")
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return target


if __name__ == "__main__":
    print(build())
