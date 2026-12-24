from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from Z_MANAGER.core.routing import resolve_context


class ResolveContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.root = self.base / "Z_ROOT"
        self.other = self.base / "OTHER"
        self.root.mkdir()
        self.other.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assert_contract(self, result: dict[str, object]) -> None:
        self.assertEqual(set(result.keys()), {"kind", "id", "candidates"})
        self.assertNotIn(str(self.base), repr(result))
        self.assertNotIn(str(self.root), repr(result))
        self.assertNotIn(str(self.other), repr(result))

    def _make_dir_link(
        self, link_path: Path, target: Path, *, strict_symlink: bool = False
    ) -> None:
        try:
            link_path.symlink_to(target, target_is_directory=True)
            return
        except (OSError, NotImplementedError):
            if strict_symlink or os.name != "nt":
                self.skipTest("symlinks unavailable in this environment")
        try:
            import _winapi

            _winapi.CreateJunction(str(target), str(link_path))
        except (ImportError, OSError):
            self.skipTest("directory links unavailable in this environment")

    def test_nested_projects_deepest_wins(self) -> None:
        outer = self.root / "outer"
        inner = outer / "inner"
        deep = inner / "src"
        deep.mkdir(parents=True)
        projects = {"outer": "outer", "inner": "outer/inner"}

        res_inner = resolve_context(self.root, deep, projects, {})
        self._assert_contract(res_inner)
        self.assertEqual(
            res_inner, {"kind": "project", "id": "inner", "candidates": []}
        )

        res_outer_root = resolve_context(self.root, outer, projects, {})
        self.assertEqual(
            res_outer_root, {"kind": "project", "id": "outer", "candidates": []}
        )

        outer_sub = outer / "docs"
        outer_sub.mkdir()
        res_outer_sub = resolve_context(self.root, outer_sub, projects, {})
        self.assertEqual(
            res_outer_sub, {"kind": "project", "id": "outer", "candidates": []}
        )

    def test_nested_domains_deepest_wins(self) -> None:
        parent = self.root / "work"
        child = parent / "team"
        sub = child / "notes"
        sub.mkdir(parents=True)
        workspaces = {"work": "work", "team": "work/team"}

        res = resolve_context(self.root, sub, {}, workspaces)
        self._assert_contract(res)
        self.assertEqual(res, {"kind": "domain", "id": "team", "candidates": []})

    def test_project_priority_over_domain_even_when_domain_is_deeper(self) -> None:
        parent = self.root / "parent"
        child = parent / "child"
        child.mkdir(parents=True)
        projects = {"parent-proj": "parent"}
        workspaces = {"child-domain": "parent/child"}

        res = resolve_context(self.root, child, projects, workspaces)
        self._assert_contract(res)
        self.assertEqual(
            res, {"kind": "project", "id": "parent-proj", "candidates": []}
        )

    def test_project_inside_domain_and_domain_fallback(self) -> None:
        domain = self.root / "work"
        app = domain / "app"
        app_src = app / "src"
        other_sub = domain / "notes"
        app_src.mkdir(parents=True)
        other_sub.mkdir(parents=True)
        projects = {"app": "work/app"}
        workspaces = {"work": "work"}

        self.assertEqual(
            resolve_context(self.root, app_src, projects, workspaces),
            {"kind": "project", "id": "app", "candidates": []},
        )
        self.assertEqual(
            resolve_context(self.root, other_sub, projects, workspaces),
            {"kind": "domain", "id": "work", "candidates": []},
        )

    def test_parallel_relative_and_absolute_paths(self) -> None:
        sub = self.other / "nested"
        sub.mkdir()

        res_rel = resolve_context(self.root, sub, {"ext": "../OTHER"}, {})
        self._assert_contract(res_rel)
        self.assertEqual(res_rel, {"kind": "project", "id": "ext", "candidates": []})

        res_abs = resolve_context(self.root, sub, {}, {"ext-ws": str(self.other)})
        self._assert_contract(res_abs)
        self.assertEqual(res_abs, {"kind": "domain", "id": "ext-ws", "candidates": []})

        self.assertEqual(
            resolve_context(self.root, sub, {}, {}),
            {"kind": "unmatched", "id": None, "candidates": []},
        )

    def test_duplicate_registration_is_ambiguous_and_sorted(self) -> None:
        same = self.root / "same"
        child = same / "child"
        child.mkdir(parents=True)
        projects = {
            "zeta": "same",
            "alpha": str(same),
            "inner": "same/child",
        }

        res_amb = resolve_context(self.root, same, projects, {})
        self._assert_contract(res_amb)
        self.assertEqual(
            res_amb,
            {"kind": "ambiguous", "id": None, "candidates": ["alpha", "zeta"]},
        )

        res_child = resolve_context(self.root, child, projects, {})
        self.assertEqual(
            res_child, {"kind": "project", "id": "inner", "candidates": []}
        )

        res_domain_amb = resolve_context(
            self.root,
            same,
            {},
            {"ws-b": "same", "ws-a": str(same)},
        )
        self.assertEqual(
            res_domain_amb,
            {"kind": "ambiguous", "id": None, "candidates": ["ws-a", "ws-b"]},
        )

    def test_same_dir_in_project_and_domain_prefers_project(self) -> None:
        shared = self.root / "shared"
        shared.mkdir()

        res = resolve_context(
            self.root,
            shared,
            {"proj": "shared"},
            {"ws": "shared"},
        )
        self._assert_contract(res)
        self.assertEqual(res, {"kind": "project", "id": "proj", "candidates": []})

    def test_same_prefix_does_not_false_match(self) -> None:
        app = self.root / "app"
        app_extra = self.root / "app-extra"
        mem_backup = self.root / "Z_MEMORY_BACKUP"
        app.mkdir()
        app_extra.mkdir()
        mem_backup.mkdir()

        self.assertEqual(
            resolve_context(self.root, app_extra, {"app": "app"}, {}),
            {"kind": "unmatched", "id": None, "candidates": []},
        )
        self.assertEqual(
            resolve_context(
                self.root, app_extra, {"app": "app", "app-extra": "app-extra"}, {}
            ),
            {"kind": "project", "id": "app-extra", "candidates": []},
        )
        self.assertEqual(
            resolve_context(self.root, mem_backup, {"backup": "Z_MEMORY_BACKUP"}, {}),
            {"kind": "project", "id": "backup", "candidates": []},
        )

    def test_missing_files_and_bad_entries(self) -> None:
        valid = self.root / "valid"
        valid.mkdir()
        plain_file = self.root / "readme.txt"
        plain_file.write_text("hi", encoding="utf-8")
        missing = self.root / "missing"

        bad_projects = {
            "url-http": "http://example.com/repo",
            "url-https": "https://example.com/repo",
            "url-file": "file:///tmp/repo",
            "unc-posix": "//server/share/dir",
            "unc-win": r"\\server\share\dir",
            "win-rel": "C:relative",
            "win-drive": "D:",
            "empty": "",
            "spaces": "   ",
            "nul-byte": "valid\x00x",
            "newline": "valid\nx",
            "missing": "missing",
            "file": "readme.txt",
            "UPPER": "valid",
            "bad_slug": "valid",
            "con": "valid",
            "nul": "valid",
            "good": "valid",
        }
        res_valid = resolve_context(self.root, valid, bad_projects, {})
        self._assert_contract(res_valid)
        self.assertEqual(res_valid, {"kind": "project", "id": "good", "candidates": []})

        self.assertEqual(
            resolve_context(self.root, missing, {"good": "valid"}, {}),
            {"kind": "unmatched", "id": None, "candidates": []},
        )
        self.assertEqual(
            resolve_context(self.root, plain_file, {"good": "valid"}, {}),
            {"kind": "unmatched", "id": None, "candidates": []},
        )
        self.assertEqual(
            resolve_context(missing, valid, {"good": "valid"}, {}),
            {"kind": "unmatched", "id": None, "candidates": []},
        )

        for bad_cwd in (
            Path("C:relative"),
            Path("D:"),
            Path("//server/share"),
            Path(r"\\server\share"),
            Path("https://example.com/repo"),
            Path("file:///tmp/repo"),
            Path("relative/sub"),
            Path("bad\x00dir"),
        ):
            res = resolve_context(self.root, bad_cwd, {"good": "valid"}, {})
            self._assert_contract(res)
            self.assertEqual(res, {"kind": "unmatched", "id": None, "candidates": []})

    def test_privacy_z_memory_any_case_blocked(self) -> None:
        valid = self.root / "valid"
        valid.mkdir()
        projects = {"mem": "Z_MEMORY", "valid": "valid"}

        for name in ("Z_MEMORY", "z_memory", "Z_Memory"):
            mem_dir = self.root / name
            mem_dir.mkdir(exist_ok=True)
            res = resolve_context(self.root, mem_dir, projects, {})
            self._assert_contract(res)
            self.assertEqual(res, {"kind": "blocked", "id": None, "candidates": []})

            nested_missing = mem_dir / "deep" / "missing"
            self.assertEqual(
                resolve_context(self.root, nested_missing, projects, {}),
                {"kind": "blocked", "id": None, "candidates": []},
            )

        mem_file = self.root / "Z_MEMORY" / "secret.md"
        mem_file.write_text("private", encoding="utf-8")
        self.assertEqual(
            resolve_context(self.root, mem_file, projects, {}),
            {"kind": "blocked", "id": None, "candidates": []},
        )

        self.assertEqual(
            resolve_context(self.root, valid, projects, {}),
            {"kind": "project", "id": "valid", "candidates": []},
        )
        self.assertEqual(
            resolve_context(self.base / "missing-root", self.root / "z_memory", {}, {}),
            {"kind": "blocked", "id": None, "candidates": []},
        )

    def test_external_symlink_inside_project_not_misreported(self) -> None:
        app = self.root / "app"
        app.mkdir()
        ext_sub = self.other / "sub"
        ext_sub.mkdir()
        link = app / "ext-link"
        self._make_dir_link(link, self.other)

        res_unmatched = resolve_context(self.root, link / "sub", {"app": "app"}, {})
        self._assert_contract(res_unmatched)
        self.assertEqual(
            res_unmatched, {"kind": "unmatched", "id": None, "candidates": []}
        )

        res_other = resolve_context(
            self.root,
            link / "sub",
            {"app": "app", "other": "../OTHER"},
            {},
        )
        self._assert_contract(res_other)
        self.assertEqual(
            res_other, {"kind": "project", "id": "other", "candidates": []}
        )

    def test_symlink_duplicate_registration_is_ambiguous(self) -> None:
        real = self.root / "real"
        real.mkdir()
        alias = self.root / "alias"
        self._make_dir_link(alias, real)

        res = resolve_context(
            self.root, real, {"b-alias": "alias", "a-real": "real"}, {}
        )
        self._assert_contract(res)
        self.assertEqual(
            res,
            {"kind": "ambiguous", "id": None, "candidates": ["a-real", "b-alias"]},
        )

    def test_symlink_to_memory_blocked(self) -> None:
        mem = self.root / "z_memory"
        mem.mkdir()
        link = self.root / "escape"
        self._make_dir_link(link, mem)

        res = resolve_context(self.root, link, {"escape": "escape"}, {})
        self._assert_contract(res)
        self.assertEqual(res, {"kind": "blocked", "id": None, "candidates": []})

    def test_memory_root_symlink_target_accessed_directly_is_blocked(self) -> None:
        vault = self.base / "vault"
        vault_sub = vault / "sub"
        vault_sub.mkdir(parents=True)
        self._make_dir_link(self.root / "Z_MEMORY", vault)

        res = resolve_context(self.root, vault_sub, {"vault": "../vault"}, {})
        self._assert_contract(res)
        self.assertEqual(res, {"kind": "blocked", "id": None, "candidates": []})

    def test_symlink_chain_to_memory_blocked(self) -> None:
        mem = self.root / "Z_Memory"
        mem.mkdir()
        link2 = self.root / "hop2"
        link1 = self.root / "hop1"
        self._make_dir_link(link2, mem, strict_symlink=True)
        self._make_dir_link(link1, link2, strict_symlink=True)

        res = resolve_context(self.root, link1, {}, {})
        self._assert_contract(res)
        self.assertEqual(res, {"kind": "blocked", "id": None, "candidates": []})

    def test_broken_symlinks(self) -> None:
        app = self.root / "app"
        app.mkdir()
        broken_normal = app / "broken"
        broken_mem = app / "broken-mem"
        try:
            broken_normal.symlink_to(
                self.base / "does-not-exist", target_is_directory=True
            )
            broken_mem.symlink_to(
                self.root / "Z_MEMORY" / "ghost", target_is_directory=True
            )
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable in this environment")

        self.assertEqual(
            resolve_context(self.root, broken_normal, {"app": "app"}, {}),
            {"kind": "unmatched", "id": None, "candidates": []},
        )
        self.assertEqual(
            resolve_context(self.root, broken_mem, {"app": "app"}, {}),
            {"kind": "blocked", "id": None, "candidates": []},
        )

    def test_does_not_scan_directories_or_read_files(self) -> None:
        proj = self.root / "proj"
        proj.mkdir()

        def _forbid(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("directory scan or file read is forbidden")

        with (
            mock.patch.object(Path, "iterdir", _forbid),
            mock.patch.object(Path, "glob", _forbid),
            mock.patch.object(Path, "rglob", _forbid),
            mock.patch.object(Path, "read_text", _forbid),
            mock.patch.object(Path, "read_bytes", _forbid),
            mock.patch.object(os, "listdir", _forbid),
            mock.patch.object(os, "scandir", _forbid),
            mock.patch.object(os, "walk", _forbid),
        ):
            res = resolve_context(self.root, proj, {"proj": "proj"}, {})
        self._assert_contract(res)
        self.assertEqual(res, {"kind": "project", "id": "proj", "candidates": []})


if __name__ == "__main__":
    unittest.main()
