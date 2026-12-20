"""Build a portable distribution from the public list, never a recursive walk."""

import os
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    ".gitignore",
    "README.md",
    "init.py",
    "Z_MANAGER/core/desk.py",
    "Z_MANAGER/core/board.html",
    "Z_MANAGER/core/domains.json",
    "templates/project.json",
    "templates/result.json",
    "templates/agent.md",
    "templates/note.md",
    "examples/field-notes/project.json",
    "examples/field-notes/route.md",
    "examples/field-notes/observations.md",
    "tools/pack.py",
    "tests/test_starter.py",
)


def build():
    payload = {}
    for name in FILES:
        src = ROOT / name
        if src.resolve() != src or not src.is_file() or src.is_symlink():
            raise ValueError(f"Missing or linked release file: {name}")
        payload[name] = src.read_bytes()
    target = ROOT / "Z_MANAGER/releases/Z_ROOT-starter.zip"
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
            if check.testzip() or len(check.namelist()) != len(FILES):
                raise ValueError("Bad archive")
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    print(build())
