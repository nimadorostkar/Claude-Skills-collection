#!/usr/bin/env python3
"""Tests for quarantine.py. Run: python test_quarantine.py"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "quarantine.py"


def run(*args):
    return subprocess.run([sys.executable, SCRIPT, *map(str, args)], capture_output=True, text=True)


class QuarantineTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def write(self, name, text, mtime=1_000_000):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        os.utime(path, (mtime, mtime))
        return path

    def files(self):
        return {str(p.relative_to(self.root)): (p.read_text(), p.stat().st_mtime)
                for p in self.root.rglob("*") if p.is_file() and "_quarantine" not in p.parts}

    def test_round_trip_restores_everything(self):
        self.write("report.pdf", "same", 1_000_000)
        self.write("sub/report (1).pdf", "same", 2_000_000)
        self.write("other.pdf", "diff")  # same size, different content
        before = self.files()

        self.assertIn("1 file(s)", run("duplicates", self.root).stdout)
        self.assertEqual(self.files(), before, "the plan alone must change nothing")

        run("duplicates", self.root, "--apply")
        self.assertEqual(set(self.files()), {"sub/report (1).pdf", "other.pdf"}, "the newest copy stays")

        manifest = self.root / "_quarantine/manifest.jsonl"
        run("restore", manifest)
        self.assertNotEqual(self.files(), before)
        self.assertEqual(run("restore", manifest, "--apply").returncode, 0)
        self.assertEqual(self.files(), before)

    def test_ignores_links_empty_files_and_dot_directories(self):
        original = self.write("a.txt", "same")
        os.link(original, self.root / "hard.txt")
        (self.root / "soft.txt").symlink_to(original)
        self.write("e1", "")
        self.write("e2", "")
        self.write(".git/x", "same")
        self.assertIn("0 file(s)", run("duplicates", self.root).stdout)

    def test_never_overwrites(self):
        self.write("a.txt", "one")
        run("move", self.root, "a.txt", "--apply")
        self.write("a.txt", "two")
        run("move", self.root, "a.txt", "--apply")
        kept = sorted(p.read_text() for p in (self.root / "_quarantine/files").iterdir())
        self.assertEqual(kept, ["one", "two"])

        # Two versions came from one path. Restoring must not stack them.
        manifest = self.root / "_quarantine/manifest.jsonl"
        self.assertEqual(run("restore", manifest, "--apply").returncode, 1)
        self.assertEqual((self.root / "a.txt").read_text(), "two")
        left = [p.read_text() for p in (self.root / "_quarantine/files").iterdir()]
        self.assertEqual(left, ["one"])

        self.write("a.txt", "three")
        result = run("restore", self.root / "_quarantine/manifest.jsonl", "--apply")
        self.assertEqual(result.returncode, 1)
        self.assertEqual((self.root / "a.txt").read_text(), "three")

    def test_refuses_paths_outside_the_root_and_moves_nothing(self):
        inside = self.write("root/in.txt", "in")
        outside = self.write("out.txt", "out")
        result = run("move", self.root / "root", "in.txt", "../out.txt", "--apply")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(inside.exists() and outside.exists())


if __name__ == "__main__":
    unittest.main()
