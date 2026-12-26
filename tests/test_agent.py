"""Black-box tests for the no-UI entry point in a clean, offline tree."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.pack import FILES, ROOT


class AgentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "测试 空间"
        for rel in FILES:
            dest = self.root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, dest)
        self.config = self.root / "Z_MANAGER/local.json"
        self.workflow_md = self.root / "Z_MANAGER/WORKFLOW.md"
        self.record = self.root / "Z_PROJECTS/records/walk/project.json"
        self.profile = self.base / "request.json"
        self.spec = json.loads(
            (self.root / "examples/organization.json").read_text("utf8")
        )
        self.save()

    def save(self):
        self.profile.write_text(json.dumps(self.spec, ensure_ascii=False), "utf8")

    def cli(self, *args, cwd=None, ok=True):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-S",
                "-X",
                "utf8",
                str(self.root / "zroot.py"),
                *args,
            ],
            cwd=cwd or self.base,
            capture_output=True,
            text=True,
            encoding="utf8",
            env={**os.environ, "PYTHONIOENCODING": "gbk"},
            stdin=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        if not ok:
            self.assertFalse(result.stdout)
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn("error", json.loads(result.stderr))
            return result.stderr
        self.assertFalse(result.stderr)
        return json.loads(result.stdout)

    def apply(self):
        plan = self.cli("plan", self.profile)
        return self.cli("apply", self.profile, "--confirm", plan["confirm"])

    def test_first_run(self):
        self.spec["goal"] += " 🎧"
        self.save()
        files = set(self.root.rglob("*"))
        self.assertFalse(self.cli("guide")["initialized"])
        pre = self.cli("plan", self.profile)
        self.assertEqual(files, set(self.root.rglob("*")))
        self.assertEqual(pre["new_records"], ["walk"])
        self.assertEqual(
            pre["writes"],
            [
                "Z_PROJECTS/records/walk/project.json",
                "Z_MANAGER/WORKFLOW.md",
                "Z_MANAGER/local.json",
            ],
        )
        self.assertIn("Z_SKILL", pre["new_directories"])
        self.cli("apply", self.profile, "--confirm", "stale", ok=False)
        self.assertFalse(self.config.exists())
        self.assertFalse(self.workflow_md.exists())
        self.assertFalse(self.record.exists())
        self.assertEqual(self.apply()["new_records"], ["walk"])
        guide = self.cli("guide")
        self.assertTrue(guide["initialized"])
        self.assertTrue(guide["workflows_configured"])
        self.assertTrue(self.workflow_md.is_file())
        handbook = self.workflow_md.read_text("utf8")
        self.assertIn("明确路线与观察重点 → 现场采集并记录编号", handbook)
        self.assertIn("交叉比对观察与路线", handbook)
        org = self.cli("roles")
        self.assertEqual(org["goal"], self.spec["goal"])
        self.assertEqual(
            {r["id"] for r in org["roles"]},
            {"lead", "review", "field", "editing", "archive"},
        )
        self.assertFalse((self.root / "init.py").exists())
        self.assertFalse((self.root / "Z_WORKSPACE/desk").exists())
        self.assertFalse((self.root / "Z_MANAGER/core/board.html").exists())
        self.assertTrue((self.root / "Z_SKILL").is_dir())
        self.assertEqual(list((self.root / "Z_MEMORY").iterdir()), [])
        self.assertFalse(self.cli("plan", self.profile)["config_changed"])
        self.assertFalse(self.cli("plan", self.profile)["writes"])
        initial = self.config.read_bytes()
        self.assertFalse(self.apply()["new_records"])
        self.assertEqual(initial, self.config.read_bytes())

    def test_minimum_goal_and_client_instructions(self):
        files = set(self.root.rglob("*"))
        snippet = self.cli("client")["instructions"]
        self.assertIn((self.root / "zroot.py").as_posix(), snippet)
        self.assertNotIn("<Z_ROOT", snippet)
        self.assertIn("context", snippet)
        self.assertEqual(set(self.root.rglob("*")), files)
        self.spec = {"goal": "把我的作品整理成摄影展"}
        self.save()
        self.assertEqual(
            self.cli("plan", self.profile)["writes"], ["Z_MANAGER/local.json"]
        )
        self.assertEqual(self.apply()["new_records"], [])
        roles = self.cli("roles")["roles"]
        self.assertEqual({r["id"] for r in roles}, {"lead", "general", "review"})
        self.assertFalse(self.record.exists())
        self.assertEqual(self.cli("context", "--brief")["kind"], "unmatched")

    def test_indirect_and_retargeted_bindings_are_rejected(self):
        project = self.root / "original"
        project.mkdir()
        self.spec["projects"][0]["root"] = "original"
        self.save()
        self.apply()
        before = self.record.read_bytes()
        project.rmdir()
        alternate = self.base / "somebody-else"
        alternate.mkdir()
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(alternate), str(project))
        else:
            project.symlink_to(alternate, target_is_directory=True)
        self.cli("plan", self.profile, ok=False)
        self.cli("context", "--brief", cwd=alternate, ok=False)
        self.assertEqual(self.record.read_bytes(), before)
        self.assertFalse(list(alternate.iterdir()))

    def test_duplicate_role_and_example_override(self):
        self.apply()
        cfg = json.loads(self.config.read_text("utf8"))
        roles = cfg["organization"]["roles"]
        roles.append(dict(roles[-1], title="重复的旧职责"))
        self.config.write_text(json.dumps(cfg), "utf8")
        self.cli("plan", self.profile, ok=False)
        self.assertEqual(json.loads(self.config.read_text("utf8")), cfg)
        roles.pop()
        cfg["projects"] = ["field-notes"]
        cfg["project_roots"] = {"field-notes": "examples/field-notes"}
        self.config.write_text(json.dumps(cfg), "utf8")
        example = self.root / "examples/field-notes/project.json"
        original = example.read_bytes()
        self.cli("context", "--brief", cwd=example.parent, ok=False)
        self.cli(
            "checkpoint",
            "--expect",
            "invalid",
            "--resume",
            "测试",
            "--next",
            "核对",
            cwd=example.parent,
            ok=False,
        )
        self.assertEqual(example.read_bytes(), original)

    def test_cross_project_version_is_not_accepted(self):
        self.spec["projects"].append(
            dict(self.spec["projects"][0], id="twin", root="examples")
        )
        self.save()
        self.apply()
        twin = self.root / "Z_PROJECTS/records/twin/project.json"
        shutil.copyfile(self.record, twin)
        first = self.cli("context", "--brief", cwd=self.root / "examples/field-notes")
        self.cli(
            "checkpoint",
            "--expect",
            first["revision"],
            "--resume",
            "测试",
            "--next",
            "核对",
            cwd=self.root / "examples",
            ok=False,
        )
        self.assertEqual(self.record.read_bytes(), twin.read_bytes())

    def test_never_overwrite_unmanaged_records_or_modify_on_bad_input(self):
        self.record.parent.mkdir(parents=True)
        self.record.write_text("my existing notes", "utf8")
        self.cli("plan", self.profile, ok=False)
        self.assertEqual(self.record.read_text("utf8"), "my existing notes")
        self.assertFalse(self.config.exists())
        for entry in ("Z_MEMORY", "Z_MEMORY/secret", "missing", "https://example.com"):
            self.spec["projects"][0].update(id="other", root=entry)
            self.save()
            self.cli("plan", self.profile, ok=False)
        self.assertFalse(self.config.exists())

    def test_rejects_changed_plan_or_conflicting_organization(self):
        pre = self.cli("plan", self.profile)
        self.spec["goal"] = "摄影展"
        self.save()
        self.cli("apply", self.profile, "--confirm", pre["confirm"], ok=False)
        self.assertFalse(self.config.exists())
        self.apply()
        before = self.config.read_bytes()
        self.spec["goal"] = "第二个目标"
        self.save()
        self.cli("plan", self.profile, ok=False)
        self.assertEqual(before, self.config.read_bytes())

    def test_existing_config_extends_without_losing_progress_or_links(self):
        old = {
            "version": 1,
            "domains": {"general": "通用", "field": "社区观察"},
            "projects": ["walk"],
            "workspaces": {"field": "examples/field-notes/route.md"},
            "links": {"项目": "README.md"},
            "extra": {"keep": True},
        }
        self.config.write_text(json.dumps(old), "utf8")
        self.record.parent.mkdir(parents=True)
        data = json.loads((self.root / "templates/project.json").read_text("utf8"))
        data.update(
            domain="field", title=self.spec["projects"][0]["title"], resume="已有记录"
        )
        self.record.write_text(json.dumps(data), "utf8")
        saved = self.record.read_bytes()
        self.assertFalse(self.apply()["new_records"])
        self.assertEqual(self.record.read_bytes(), saved)
        cfg = json.loads(self.config.read_text("utf8"))
        for key in ("links", "extra", "workspaces"):
            self.assertEqual(old[key], cfg[key])
        self.assertEqual(cfg["domain_roots"]["field"], "examples")
        self.spec["domains"]["photo"] = "摄影"
        self.save()
        self.apply()
        self.assertIn("photo", {r["id"] for r in self.cli("roles")["roles"]})
        self.assertEqual(saved, self.record.read_bytes())

    def test_minimal_context_and_optimistic_checkpoint(self):
        other = self.base / "平行 目录"
        other.mkdir()
        self.spec["projects"].append(
            {
                "id": "other",
                "title": "另一项目",
                "domain": "field",
                "root": "../平行 目录",
            }
        )
        self.save()
        self.apply()
        cwd = self.root / "examples/field-notes"
        self.assertEqual(
            self.cli("context", cwd=cwd),
            {"kind": "project", "id": "walk", "candidates": []},
        )
        self.assertEqual(self.cli("context", "--cwd", other)["id"], "other")
        self.assertFalse(list(other.iterdir()))
        for path, kind in [
            (cwd.parent, "domain"),
            (self.base, "unmatched"),
            (self.root / "Z_MEMORY", "blocked"),
        ]:
            result = self.cli("context", "--brief", "--cwd", path)
            self.assertEqual(result["kind"], kind)
            self.assertNotIn("brief", result)
        brief = self.cli("context", "--brief", cwd=cwd)
        self.assertIn("林荫道", brief["brief"])
        self.assertIn("工作流阶段", brief["brief"])
        self.assertIn("明确路线与观察重点", brief["brief"])
        self.assertEqual(brief["workflow"]["stages"][0], "明确路线与观察重点")
        self.assertNotIn("另一项目", brief["brief"])
        wf_all = self.cli("workflow")
        self.assertEqual(set(wf_all["workflows"]), {"field", "editing"})
        self.assertEqual(wf_all["handbook"], "Z_MANAGER/WORKFLOW.md")
        wf_domain = self.cli("workflow", "--domain", "editing")
        self.assertEqual(wf_domain["workflow"]["deliverables"][0], "社区散步指南初稿")
        wf_cwd_domain = self.cli("workflow", "--cwd", cwd.parent)
        self.assertEqual(wf_cwd_domain["kind"], "domain")
        self.assertEqual(wf_cwd_domain["workflow"]["stages"][0], "明确路线与观察重点")
        wf_cwd_proj = self.cli("workflow", "--cwd", cwd)
        self.assertEqual(wf_cwd_proj["kind"], "project")
        self.assertEqual(wf_cwd_proj["domain"], "field")
        self.assertEqual(self.cli("workflow", "--cwd", self.base)["kind"], "unmatched")
        self.assertEqual(
            self.cli("workflow", "--cwd", self.root / "Z_MEMORY")["kind"], "blocked"
        )
        original = json.loads(self.record.read_text("utf8"))
        args = [
            "checkpoint",
            "--expect",
            brief["revision"],
            "--resume",
            "已核对两处观察",
            "--next",
            "补充一个采样点",
        ]
        self.cli(*args, ok=False)
        doc = self.cli(*args, cwd=cwd)
        self.assertNotEqual(doc["revision"], brief["revision"])
        self.cli(*args, cwd=cwd, ok=False)
        self.apply()
        original.update(resume="已核对两处观察", next="补充一个采样点")
        self.assertEqual(json.loads(self.record.read_text("utf8")), original)
        updated = self.cli("context", "--brief", "--cwd", cwd)
        self.assertEqual(updated["revision"], doc["revision"])
        self.assertIn("补充一个采样点", updated["brief"])

    def test_outer_root_is_exact_and_does_not_claim_other_libraries(self):
        self.apply()
        cfg = json.loads(self.config.read_text("utf8"))
        cfg["root_project"] = "walk"
        self.config.write_text(json.dumps(cfg), "utf8")
        self.assertEqual(self.cli("context", cwd=self.root)["id"], "walk")
        self.assertEqual(
            self.cli("context", cwd=self.root / "Z_KNOWLEDGE")["kind"], "unmatched"
        )
        self.assertEqual(
            self.cli("context", cwd=self.root / "Z_MEMORY")["kind"], "blocked"
        )
        self.assertEqual(
            self.cli("context", cwd=self.root / "examples")["kind"], "domain"
        )

    def test_ambiguous_has_no_brief(self):
        item = self.spec["projects"][0]
        self.spec["projects"].append(dict(item, id="walk2"))
        self.save()
        self.apply()
        cwd = self.root / item["root"]
        answer = self.cli("context", "--brief", cwd=cwd)
        self.assertEqual(
            answer, {"kind": "ambiguous", "id": None, "candidates": ["walk", "walk2"]}
        )

    def test_inventory_maps_explicit_role_only(self):
        self.apply()
        folder = self.base / "skills" / "pdf"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("sample", "utf8")
        config = self.base / "config.json"
        marker = "SECRET_LOCAL_VALUE"
        config.write_text(
            json.dumps(
                {"mcpServers": {"notes": {"command": marker, "env": {"PASS": marker}}}}
            ),
            "utf8",
        )
        old = self.config.read_bytes()
        self.cli("inventory", ok=False)
        report = self.cli(
            "inventory", "--skill", "test=skills", "--mcp", "test=config.json"
        )
        self.assertNotIn(marker, str(report))
        self.assertEqual(
            report["roles"],
            [
                {
                    "id": "archive",
                    "skills": {"pdf": ["single"]},
                    "tools": {"notes": "declared"},
                }
            ],
        )
        self.assertEqual(
            report["workflows"],
            [
                {
                    "domain": "editing",
                    "skills": {"pdf": ["single"]},
                    "tools": {"notes": "declared"},
                },
                {"domain": "field", "skills": {}, "tools": {"notes": "declared"}},
            ],
        )
        self.assertEqual(report["mcp"][0]["state"], "declared")
        self.assertEqual(self.config.read_bytes(), old)

    def test_workflow_validation_and_conflict(self):
        self.spec["workflows"]["unknown"] = {"summary": "test", "stages": ["step"]}
        self.save()
        self.cli("plan", self.profile, ok=False)
        del self.spec["workflows"]["unknown"]
        self.spec["workflows"]["field"]["stages"] = []
        self.save()
        self.cli("plan", self.profile, ok=False)
        self.spec["workflows"]["field"]["stages"] = ["阶段一", "阶段二"]
        self.save()
        self.apply()
        before = self.config.read_bytes()
        before_md = self.workflow_md.read_bytes()
        self.spec["workflows"]["field"]["stages"] = ["冲突改动"]
        self.save()
        self.cli("plan", self.profile, ok=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(self.workflow_md.read_bytes(), before_md)

    def test_lock_and_profile_validation(self):
        lock = self.root / "Z_MANAGER/.organization.lock"
        lock.write_text("another owner", "utf8")
        pre = self.cli("plan", self.profile)
        self.cli("apply", self.profile, "--confirm", pre["confirm"], ok=False)
        self.assertEqual(lock.read_text("utf8"), "another owner")
        self.assertFalse(self.config.exists())
        self.spec["extra"] = "unexpected"
        self.save()
        self.cli("plan", self.profile, ok=False)
