#!/usr/bin/env python3
"""Tests for install.py, against a small fake repository in a temporary directory.

Run: python scripts/test_install.py
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install

REAL_ROOT = install.ROOT


def make_repo(root: Path) -> None:
    """Three skills in two categories, one pack, and a stray __pycache__."""
    for cat, name in [("backend", "api-design"), ("backend", "caching"), ("data", "postgres")]:
        folder = root / "skills" / cat / name
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(f"---\nname: {name}\n---\n# {name}\n")
    (root / "skills/backend/caching/scripts").mkdir()
    (root / "skills/backend/caching/scripts/warm.py").write_text("print('warm')\n")
    (root / "skills/backend/caching/__pycache__").mkdir()
    (root / "skills/backend/caching/__pycache__/x.pyc").write_bytes(b"\0")
    plugins = [
        {"name": "starter", "category": "pack", "skills": ["./skills/backend/caching", "./skills/data/postgres"]},
        {"name": "backend", "category": "backend",
         "skills": ["./skills/backend/api-design", "./skills/backend/caching"]},
        {"name": "data", "category": "data", "skills": ["./skills/data/postgres"]},
    ]
    (root / ".claude-plugin").mkdir()
    (root / ".claude-plugin/marketplace.json").write_text(json.dumps({"plugins": plugins}))


class InstallTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo, self.dest = self.tmp / "repo", self.tmp / "dest"
        make_repo(self.repo)
        patch = mock.patch.object(install, "ROOT", self.repo)
        patch.start()
        self.addCleanup(patch.stop)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = install.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_names_expand_in_order_without_repeats(self):
        skills, packs, cats = install.catalog()
        chosen, unknown = install.resolve(["starter", "backend", "postgres", "nope"], skills, packs, cats)
        self.assertEqual(chosen, ["caching", "postgres", "api-design"])
        self.assertEqual(unknown, ["nope"])

    def test_an_unknown_name_fails_and_suggests(self):
        code, _, err = self.run_cli("cachng", "--dest", str(self.dest))
        self.assertEqual(code, 1)
        self.assertIn("Did you mean: caching", err)
        self.assertFalse(self.dest.exists())

    def test_copy_leaves_out_bytecode_and_never_overwrites_silently(self):
        self.assertEqual(self.run_cli("starter", "--dest", str(self.dest))[0], 0)
        self.assertTrue((self.dest / "caching/scripts/warm.py").is_file())
        self.assertFalse((self.dest / "caching/__pycache__").exists())

        (self.dest / "caching/SKILL.md").write_text("edited by the user\n")
        _, out, _ = self.run_cli("caching", "--dest", str(self.dest))
        self.assertIn("exists, skipped", out)
        self.assertEqual((self.dest / "caching/SKILL.md").read_text(), "edited by the user\n")

        self.run_cli("caching", "--dest", str(self.dest), "--force")
        self.assertIn("name: caching", (self.dest / "caching/SKILL.md").read_text())

    def test_link_points_into_the_repository(self):
        self.run_cli("postgres", "--dest", str(self.dest), "--link")
        link = self.dest / "postgres"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), (self.repo / "skills/data/postgres").resolve())
        self.assertIn("already linked", self.run_cli("postgres", "--dest", str(self.dest), "--link")[1])

    def test_dry_run_changes_nothing(self):
        code, out, _ = self.run_cli("backend", "--dest", str(self.dest), "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("Would change: 2 of 2", out)
        self.assertFalse(self.dest.exists())

    def test_uninstall_keeps_what_the_user_changed(self):
        self.run_cli("api-design", "caching", "--dest", str(self.dest))
        self.run_cli("postgres", "--dest", str(self.dest), "--link")
        (self.dest / "caching/notes.md").write_text("mine\n")

        _, out, _ = self.run_cli("api-design", "caching", "postgres", "--dest", str(self.dest), "--uninstall")
        self.assertFalse((self.dest / "api-design").exists())     # an unchanged copy
        self.assertFalse((self.dest / "postgres").is_symlink())   # a link into the repository
        self.assertTrue((self.dest / "caching/notes.md").exists())
        self.assertIn("changed since install, kept", out)

    def test_zip_holds_the_skill_folder_at_its_root(self):
        self.run_cli("caching", "--zip", str(self.dest))
        with zipfile.ZipFile(self.dest / "caching.zip") as zf:
            names = sorted(zf.namelist())
        self.assertEqual(names, ["caching/SKILL.md", "caching/scripts/warm.py"])

    def test_agent_and_project_choose_the_directory(self):
        home, project = self.tmp / "home", self.tmp / "project"
        project.mkdir()
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(project)
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            self.run_cli("postgres")
            self.run_cli("postgres", "--agent", "agents")
            self.run_cli("postgres", "--agent", "copilot", "--project")
        self.assertTrue((home / ".claude/skills/postgres/SKILL.md").is_file())
        self.assertTrue((home / ".agents/skills/postgres/SKILL.md").is_file())
        self.assertTrue((project / ".github/skills/postgres/SKILL.md").is_file())


class RealRepositoryTest(unittest.TestCase):
    def test_every_pack_and_category_resolves(self):
        with mock.patch.object(install, "ROOT", REAL_ROOT):
            skills, packs, cats = install.catalog()
        sys.path.insert(0, str(REAL_ROOT / "scripts"))
        from build_index import CATEGORIES, PACKS
        self.assertEqual(set(packs), set(PACKS))
        self.assertEqual(set(cats), set(CATEGORIES))
        for name, members in {**packs, **cats}.items():
            with self.subTest(name):
                self.assertTrue(members)
                self.assertTrue(set(members) <= set(skills), set(members) - set(skills))


if __name__ == "__main__":
    unittest.main()
