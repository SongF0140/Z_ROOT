"""Build a portable distribution from the public list, never a recursive walk."""

import argparse
import os
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT_FILES = (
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
FILES = AGENT_FILES + (
    "init.py",
    "Z_MANAGER/core/board.html",
    "tests/test_starter.py",
)


def build(*, agent_only=False):
    payload = {}
    selected = AGENT_FILES if agent_only else FILES
    for name in selected:
        src = ROOT / name
        if src.resolve() != src or not src.is_file() or src.is_symlink():
            raise ValueError(f"Missing or linked release file: {name}")
        payload[name] = src.read_bytes()
    archive = "Z_ROOT-agent.zip" if agent_only else "Z_ROOT-starter.zip"
    target = ROOT / "Z_MANAGER/releases" / archive
    if target.resolve() != target or target.is_symlink():
        raise ValueError("Unexpected output path")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        with zipfile.ZipFile(tmp, "w") as out:
            for name, content in payload.items():
                info = zipfile.ZipInfo("Z_ROOT/" + name)
                out.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(tmp) as check:
            if check.testzip() or len(check.namelist()) != len(selected):
                raise ValueError("Bad archive")
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent-only", action="store_true", help="仅打包无前端版本")
    options = parser.parse_args()
    print(build(agent_only=options.agent_only or not (ROOT / "init.py").exists()))
