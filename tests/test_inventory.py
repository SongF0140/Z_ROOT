"""Exercise inventory only against temporary synthetic inputs."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Z_MANAGER.core import inventory as subject


class InventoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.roots = {key: self.base / key for key in ("b", "a")}
        for root in self.roots.values():
            root.mkdir()

    def skill(self, client="a", name="tool", data=b"sample"):
        folder = self.roots[client] / name
        (folder / "scripts").mkdir(parents=True)
        (folder / "SKILL.md").write_bytes(b"test")
        (folder / "scripts" / "run.py").write_bytes(data)
        return folder

    def scan(self):
        return subject.inventory(self.roots, {})

    def test_empty_and_direct_children_only(self):
        self.skill(name="outer/inner")
        self.assertEqual(self.scan(), {"skills": [], "mcp": [], "warnings": []})
        self.assertEqual(subject.inventory({}, {}), self.scan())
        self.skill(name="single")
        (row,) = self.scan()["skills"]
        self.assertEqual((row["name"], row["state"]), ("single", "single"))
        self.assertRegex(row["sha256"], r"^[0-9a-f]{64}$")

    def test_duplicate_order_and_source_unchanged(self):
        self.skill("b")
        self.skill("a")

        def snapshot():
            return {
                p: (p.read_bytes(), p.stat().st_mtime_ns)
                for p in self.base.rglob("*")
                if p.is_file()
            }

        before = snapshot()
        result = self.scan()
        a, b = result["skills"]
        self.assertEqual([a["client"], b["client"]], ["a", "b"])
        self.assertEqual(a["state"], "duplicate")
        self.assertEqual(b["state"], "duplicate")
        self.assertEqual(a["sha256"], b["sha256"])
        self.assertFalse(result["warnings"])
        self.assertEqual(
            result, subject.inventory(dict(reversed(self.roots.items())), {})
        )
        self.assertEqual(snapshot(), before)

    def test_different_dependency_contents_and_names(self):
        self.skill("a")
        script = self.skill("b", data=b"changed") / "scripts" / "run.py"

        def check():
            a, b = self.scan()["skills"]
            self.assertEqual([a["state"], b["state"]], ["conflict", "conflict"])
            self.assertNotEqual(a["sha256"], b["sha256"])

        check()
        script.write_bytes(b"sample")
        script.rename(script.with_name("other.py"))
        check()

    def test_protected_or_hidden_child_prevents_duplicate(self):
        folder = self.skill("a")
        self.skill("b")
        for name in (
            ".env",
            ".git",
            ".hidden",
            "Z_MEMORY",
            "credentials.json",
            "api_key.txt",
            "id_rsa",
            "private.pem",
            "secrets.toml",
        ):
            with self.subTest(name=name):
                path = folder / name
                path.write_bytes(b"do-not-echo")
                report = self.scan()
                a, b = report["skills"]
                self.assertEqual(a["state"], "incomplete")
                self.assertIsNone(a["sha256"])
                self.assertNotEqual(b["state"], "duplicate")
                self.assertTrue(report["warnings"])
                self.assertNotIn("do-not-echo", str(report))
                path.unlink()

    def test_limits_and_access_errors(self):
        self.skill()
        for key, number in (("_MAX_FILE", 4), ("_MAX_DEPTH", 0), ("_MAX_CHILDREN", 1)):
            with self.subTest(limit=key), patch.object(subject, key, number):
                (row,) = self.scan()["skills"]
                self.assertEqual((row["state"], row["sha256"]), ("incomplete", None))
        with patch.object(Path, "open", side_effect=PermissionError("sensitive-error")):
            report = self.scan()
        self.assertTrue(report["warnings"])
        self.assertEqual(report["skills"][0]["state"], "incomplete")
        self.assertNotIn("sensitive-error", str(report))
        self.assertNotIn(self.base.name, str(report))

    def test_forbidden_ancestors_and_traversal(self):
        for name in ("z_memory", ".git"):
            root = self.base / name / "tools"
            root.mkdir(parents=True)
            config = root / "config.json"
            config.write_text('{"mcpServers":{"private":{}}}', encoding="utf8")
            with patch.object(subject.os, "scandir", side_effect=AssertionError):
                report = subject.inventory({"a": root}, {"a": config})
            self.assertFalse(report["mcp"])
            self.assertTrue(report["warnings"])
        self.skill()
        report = subject.inventory({"a": self.base / "b" / ".." / "a"}, {})
        self.assertFalse(report["skills"])
        self.assertTrue(report["warnings"])

    def test_symlink_inside_skill(self):
        folder = self.skill()
        try:
            (folder / "linked").symlink_to(self.roots["b"], target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("No local symlink support")
        (row,) = self.scan()["skills"]
        self.assertEqual((row["state"], row["sha256"]), ("incomplete", None))

    @unittest.skipUnless(os.name == "nt", "Windows junction")
    def test_junction_in_tree_and_ancestor(self):
        import _winapi

        folder = self.skill()
        target = self.base / "target"
        (target / "tools").mkdir(parents=True)
        (target / "config.json").write_bytes(b'{"mcpServers":{"hidden":{}}}')
        link = folder / "linked"
        _winapi.CreateJunction(str(target), str(link))
        self.addCleanup(link.rmdir)
        (row,) = self.scan()["skills"]
        self.assertEqual((row["state"], row["sha256"]), ("incomplete", None))
        with patch.object(subject.os, "scandir", side_effect=AssertionError):
            report = subject.inventory(
                {"a": link / "tools"}, {"b": link / "config.json"}
            )
        self.assertFalse(report["mcp"])
        self.assertTrue(report["warnings"])

    def test_json_only_exposes_safe_server_names(self):
        conf = self.base / "config.json"
        raw = json.dumps(
            {
                "mcpServers": {
                    "z": {
                        "command": "never-run",
                        "env": {"API_KEY": "sensitive-value"},
                    },
                    "https://internal.invalid": {},
                    "sk-fakevalue": {},
                    "../private": {},
                },
                "mcp_servers": {"alpha": {"url": "http://restricted.invalid"}},
            }
        ).encode()
        conf.write_bytes(raw)
        report = subject.inventory({}, {"desk": conf})
        self.assertEqual(
            report["mcp"],
            [
                {"name": name, "client": "desk", "state": "declared"}
                for name in ("alpha", "z")
            ],
        )
        self.assertTrue(report["warnings"])
        for piece in (
            "sensitive",
            "API_KEY",
            "invalid",
            "never-run",
            "fakevalue",
            "private",
            self.base.name,
        ):
            self.assertNotIn(piece, str(report))
        self.assertEqual(conf.read_bytes(), raw)

    def test_malformed_and_missing_configs(self):
        conf = self.base / "config.json"
        for raw in (b'{"sensitive":', b"\xff", b"[]", b'{"mcpServers":[]}'):
            conf.write_bytes(raw)
            result = subject.inventory({}, {"a": conf, "b": self.base / "missing.json"})
            self.assertTrue(result["warnings"])
            self.assertFalse(result["mcp"])
            self.assertNotIn("sensitive", str(result))
            self.assertNotIn(self.base.name, str(result))

    def test_toml_and_python_310_fallback(self):
        conf = self.base / "config.toml"
        conf.write_bytes(b'[mcp_servers.demo]\ncommand="sensitive"\n')
        if subject.tomllib is not None:
            report = subject.inventory({}, {"a": conf})
            self.assertEqual(
                report["mcp"], [{"name": "demo", "client": "a", "state": "declared"}]
            )
            self.assertNotIn("sensitive", str(report))
        with patch.object(subject, "tomllib", None):
            report = subject.inventory({}, {"a": conf})
            self.assertFalse(report["mcp"])
            self.assertIn("tomllib", str(report["warnings"]))

    def test_one_directory_shared_by_clients_stays_single(self):
        self.skill("a")
        report = subject.inventory({"a": self.roots["a"], "b": self.roots["a"]}, {})
        self.assertEqual([r["state"] for r in report["skills"]], ["single", "single"])
        self.assertFalse(report["warnings"])

    def test_only_explicit_dot_mcp_config_allowed(self):
        for name in (".mcp.json", ".hidden.json"):
            path = self.base / name
            path.write_bytes(b'{"mcpServers":{"demo":{}}}')
            report = subject.inventory({}, {"a": path})
            self.assertEqual(bool(report["mcp"]), name == ".mcp.json")
            self.assertEqual(bool(report["warnings"]), name != ".mcp.json")

    def test_short_read_is_incomplete(self):
        self.skill()
        original = Path.open

        def truncated(path, *args, **kwargs):
            stream = original(path, *args, **kwargs)
            stream.seek(1)
            return stream

        with patch.object(Path, "open", truncated):
            (row,) = self.scan()["skills"]
        self.assertEqual((row["state"], row["sha256"]), ("incomplete", None))

    def test_unc_blocked_before_access(self):
        path = Path("//unavailable.invalid/shared/tools")
        with patch.object(Path, "lstat", side_effect=AssertionError):
            report = subject.inventory({"a": path}, {"b": path / "config.json"})
        self.assertFalse(report["mcp"])
        self.assertFalse(report["skills"])
        self.assertTrue(report["warnings"])

    def test_embedded_credential_and_changing_tree_are_incomplete(self):
        folder = self.skill(data=b'{"api_key":"sensitive-value"}')
        report = self.scan()
        self.assertNotIn("sensitive", str(report))
        self.assertEqual(report["skills"][0]["state"], "incomplete")
        (folder / "scripts" / "run.py").write_bytes(b"ok")
        original = subject._read

        def changed(*args):
            data = original(*args)
            os.utime(folder, (1234567890, 1234567890))
            return data

        with patch.object(subject, "_read", changed):
            (row,) = self.scan()["skills"]
        self.assertEqual((row["state"], row["sha256"]), ("incomplete", None))
