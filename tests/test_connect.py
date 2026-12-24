"""Exercise real file edits exclusively under a temporary home."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from tools.pack import AGENT_FILES, ROOT
from Z_MANAGER.core import connect as mod


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "模拟 用户"
        self.root = self.base / "总 根"
        self.root.mkdir()
        (self.root / "zroot.py").write_text("# fixture", "utf8")
        self.codex = self.home / "custom codex/AGENTS.md"
        self.codex.parent.mkdir(parents=True)
        self.agy = self.home / ".gemini/config/rules/z-root.md"
        env = {
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "CODEX_HOME": str(self.codex.parent),
        }
        overrides = patch.dict(os.environ, env)
        overrides.start()
        self.addCleanup(overrides.stop)
        self.assertEqual(mod._location("codex"), self.codex)
        self.assertEqual(mod._location("antigravity"), self.agy)
        self.clients = ["codex", "antigravity"]

    def plan(self, **options):
        return mod.connect(self.root, self.clients, **options)

    def apply(self, **options):
        plan = self.plan(**options)
        return self.plan(confirm=plan["confirm"], **options)

    def test_preview_backup_idempotence_and_exact_reversal(self):
        existing = b"\xef\xbb\xbf<!-- z_SKILL:protocol:begin -->\r\npersonal\r\n<!-- z_SKILL:protocol:end -->"
        self.codex.write_bytes(existing)
        before = set(self.home.rglob("*"))
        plan = self.plan()
        self.assertEqual(before, set(self.home.rglob("*")))
        self.assertNotIn("personal", json.dumps(plan))
        self.assertTrue(self.apply()["applied"])
        self.assertTrue(self.codex.read_bytes().startswith(existing))
        self.assertIn((self.root / "zroot.py").as_posix(), self.codex.read_text("utf8"))
        self.assertTrue(
            self.agy.read_bytes().startswith(b"---\ntrigger: always_on\n---")
        )
        self.assertFalse(any(c["changed"] for c in self.apply()["clients"]))
        self.assertEqual(self.codex.read_bytes().count(b"Z_ROOT:auto:begin"), 1)
        self.assertEqual(next(self.codex.parent.rglob("*.bak")).read_bytes(), existing)
        self.codex.write_bytes(self.codex.read_bytes() + b"\nuser-added\n")
        self.apply(remove=True)
        self.assertEqual(self.codex.read_bytes(), existing + b"\nuser-added\n")
        self.assertFalse(self.agy.exists())
        self.assertFalse(any(i["changed"] for i in self.plan(remove=True)["clients"]))

    def test_protocol_editor_uses_windows_line_endings(self):
        self.codex.write_bytes(b"original\n")
        self.apply()
        updated = (
            self.codex.read_bytes()
            .replace(b"original", b"refreshed")
            .replace(b"\n", b"\r\n")
        )
        self.codex.write_bytes(updated)
        self.assertFalse(any(c["changed"] for c in self.plan()["clients"]))
        self.apply(remove=True)
        self.assertEqual(self.codex.read_bytes(), b"refreshed\r\n")

    def test_stale_digest_and_client_selection(self):
        plan = self.plan()
        self.codex.write_text("changed", "utf8")
        with self.assertRaises(ValueError):
            self.plan(confirm=plan["confirm"])
        self.assertFalse(self.agy.exists())
        self.assertEqual(self.codex.read_text("utf8"), "changed")
        with self.assertRaises(ValueError):
            mod.connect(self.root, ["codex"], confirm=self.plan()["confirm"])
        with self.assertRaises(ValueError):
            mod.connect(self.root, [])

    def test_other_owner_override_and_drift(self):
        self.codex.write_text("<!-- Z_ROOT:auto:begin ", "utf8")
        with self.assertRaises(ValueError):
            self.plan()
        self.codex.write_text("original", "utf8")
        override = self.codex.with_name("AGENTS.override.md")
        override.write_text("other rules", "utf8")
        with self.assertRaises(ValueError):
            self.plan()
        override.unlink()
        self.apply()
        (self.base / "zroot.py").write_text("# other", "utf8")
        with self.assertRaises(ValueError):
            mod.connect(self.base, self.clients, remove=True)
        self.codex.write_bytes(
            self.codex.read_bytes().replace(b"checkpoint", b"changed")
        )
        with self.assertRaises(ValueError):
            self.plan(remove=True)
        self.assertTrue(self.agy.exists())

    def test_do_not_claim_other_rules_or_links(self):
        self.agy.parent.mkdir(parents=True)
        self.agy.write_text("unmanaged", "utf8")
        with self.assertRaises(ValueError):
            self.plan()
        self.agy.unlink()
        os.link(self.root / "zroot.py", self.codex)
        with self.assertRaises(ValueError):
            self.plan()
        self.assertFalse(self.agy.exists())

    def test_interrupted_second_write_reverses_first(self):
        fn = mod._replace

        def failed(path, before, after):
            if path == self.codex:
                raise OSError("simulated conflict")
            return fn(path, before, after)

        with patch.object(mod, "_replace", failed), self.assertRaises(OSError):
            self.apply()
        self.assertFalse(self.agy.exists())
        self.assertFalse(self.codex.exists())

    def test_linked_source_is_preserved_and_linked_config_refused(self):
        target = self.base / "external"
        target.mkdir()
        (target / "marker").write_text("keep", "utf8")
        for entry in [self.root / "Z_SKILL", self.home / ".gemini"]:
            if os.name == "nt":
                import _winapi

                _winapi.CreateJunction(str(target), str(entry))
            else:
                entry.symlink_to(target, target_is_directory=True)
        self.assertEqual(mod.skill_hint(self.root)["state"], "linked")
        self.assertIsNone(mod.skill_hint(self.root)["clone_after_approval"])
        with self.assertRaises(ValueError):
            self.plan()
        self.assertEqual([p.name for p in target.iterdir()], ["marker"])

    def test_clone_layout_excludes_nested_repository_and_private_data(self):
        for name in AGENT_FILES:
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((ROOT / name).read_bytes())
        skill = self.root / "Z_SKILL"
        self.assertEqual(mod.skill_hint(self.root)["state"], "missing")
        url = "https://github.com/SongF0140/Z_SKILL.git"
        args = ["git", "clone", url, "Z_SKILL"]
        self.assertEqual(mod.skill_hint(self.root)["clone_after_approval"], args)
        self.assertIn(
            " ".join(args),
            (self.root / ".agents/skills/z-skill/SKILL.md").read_text("utf8"),
        )
        skill.mkdir()
        self.assertEqual(mod.skill_hint(self.root)["state"], "empty")
        self.assertEqual(mod.skill_hint(self.root)["clone_after_approval"], args)
        (skill / ".git").mkdir()
        (skill / "private.txt").write_text("NESTED_PRIVATE_FIXTURE", "utf8")
        self.assertEqual(mod.skill_hint(self.root)["state"], "existing")
        self.assertIsNone(mod.skill_hint(self.root)["clone_after_approval"])

        def run(*args):
            return subprocess.check_output(
                [sys.executable, "-B", "-X", "utf8", *args], cwd=self.root
            )

        guide = json.loads(run("zroot.py", "guide"))
        self.assertEqual(guide["z_skill"]["target"], "Z_SKILL")
        self.assertTrue(guide["z_skill"]["optional"])
        args = ["zroot.py", "connect", "--client", "codex"]
        for opt in [[], ["--remove"]]:
            plan = json.loads(run(*args, *opt))
            self.assertTrue(
                json.loads(run(*args, *opt, "--confirm", plan["confirm"]))["applied"]
            )
        self.assertFalse(self.codex.exists())
        self.assertFalse(self.agy.exists())
        run("tools/pack.py", "--agent-only")
        with zipfile.ZipFile(self.root / "Z_MANAGER/releases/Z_ROOT-agent.zip") as z:
            self.assertEqual(len(z.namelist()), len(AGENT_FILES))
            self.assertFalse(any("Z_ROOT/Z_SKILL/" in name for name in z.namelist()))
