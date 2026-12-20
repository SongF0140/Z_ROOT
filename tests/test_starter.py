"""Run the shipped CLI against isolated copies, never the live workspace."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path

from tools.pack import FILES, ROOT


class StarterTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "通用 工作台"
        for name in FILES:
            dest = self.root / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / name, dest)
        self.page = self.root / "Z_WORKSPACE/desk/index.html"
        self.config = self.root / "Z_MANAGER/local.json"
        self.record = self.root / "Z_PROJECTS/records/trees/project.json"

    def cli(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(self.root / "init.py"), *args],
            cwd=self.base,
            capture_output=True,
            encoding="utf8",
            stdin=subprocess.DEVNULL,
            check=False,
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)
        return result.stdout

    def test_bootstrap(self):
        self.cli("--yes")
        initial = self.page.read_bytes()
        self.assertIn("社区声音地图", initial.decode())
        self.assertEqual(len(list(self.root.glob("Z_*"))), 8)
        self.cli()
        self.assertEqual(initial, self.page.read_bytes())
        self.cli("--check")
        self.assertIn("示例", self.cli("--brief", "field-notes"))

    def test_custom_workspace(self):
        workspace = self.base / "图片 #1"
        workspace.mkdir()
        self.cli(
            "--domain",
            "photo=摄影",
            "--workspace",
            "photo=../图片 #1",
            "--new",
            "trees",
            "--title",
            "冬天的树",
            "--source",
            "../图片 #1",
        )
        self.cli("--check")
        self.assertIn("%231", self.page.read_text("utf8"))
        self.assertEqual(list(workspace.iterdir()), [])
        data = json.loads(self.record.read_text("utf8"))
        data["resume"] = "已核对样片"
        data["results"] = [
            {
                "title": "样片",
                "description": "一张照片",
                "path": "README.md",
                "evidence": "templates/note.md",
            }
        ]
        self.record.write_text(json.dumps(data), "utf8")
        saved = self.record.read_bytes()
        self.cli("--check", ok=False)
        self.cli()
        self.assertEqual(self.record.read_bytes(), saved)
        self.cli("--check")
        self.assertNotIn("社区声音地图", self.page.read_text("utf8"))
        self.cli("--new", "other", "--title", "别的项目")
        text = self.cli("--brief", "trees")
        self.assertIn("已核对样片", text)
        self.assertIn("templates/note.md", text)
        self.assertNotIn("别的项目", text)
        self.cli("--brief", "unknown", ok=False)
        self.cli("--new", "trees", ok=False)
        self.assertEqual(self.record.read_bytes(), saved)

    def test_preserve_on_error(self):
        self.cli("--new", "trees")
        old = self.page.read_bytes(), self.config.read_bytes()
        for args in [
            ("--new", "../bad"),
            ("--new", "aux"),
            ("--link", "hidden=Z_MEMORY"),
            ("--workspace", "unknown=."),
            ("--domain", "general=替换"),
            ("--domain", "software", "--workspace", "software=missing"),
            ("--check", "--new", "bad"),
        ]:
            self.cli(*args, ok=False)
            self.assertEqual(old, (self.page.read_bytes(), self.config.read_bytes()))
        data = json.loads(self.record.read_text("utf8"))
        data["results"] = [
            {
                "title": "报告",
                "description": "说明",
                "path": "README.md",
                "evidence": "missing.txt",
            }
        ]
        self.record.write_text(json.dumps(data), "utf8")
        self.cli(ok=False)
        self.assertEqual(old, (self.page.read_bytes(), self.config.read_bytes()))

    def test_safe_text(self):
        self.cli("--new", "trees", "--title", "</script><img src=x>")
        html = self.page.read_text("utf8")
        self.assertNotIn("</script><img", html)
        self.assertIn("\\u003c/script>", html)

    def test_release(self):
        marker = uuid.uuid4().hex
        self.cli("--new", "trees", "--title", marker)
        (self.root / "Z_MANAGER/registry.json").write_text(marker, "utf8")
        (self.root / "Z_MEMORY/private.txt").write_text(marker, "utf8")
        (self.root / "templates/private.json").write_text(marker, "utf8")
        subprocess.run(
            [sys.executable, "-B", str(self.root / "tools/pack.py")],
            cwd=self.base,
            check=True,
            capture_output=True,
        )
        with zipfile.ZipFile(self.root / "Z_MANAGER/releases/Z_ROOT-starter.zip") as z:
            self.assertEqual(set(z.namelist()), {"Z_ROOT/" + f for f in FILES})
            for name in z.namelist():
                self.assertNotIn(marker.encode(), z.read(name))
        if shutil.which("git"):
            subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
            actual = subprocess.check_output(
                ["git", "ls-files", "--others", "--exclude-standard"],
                cwd=self.root,
                encoding="utf8",
            )
            self.assertEqual(set(actual.splitlines()), set(FILES))
