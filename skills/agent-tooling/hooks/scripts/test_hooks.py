#!/usr/bin/env python3
"""Run the hook scripts the way the agent does: JSON on stdin, exit code out."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = "/work/app"

BLOCKED = [
    "rm -rf /",
    "rm -r -f /etc",
    "rm --recursive ~/Documents",
    "cd build;rm -rf /opt/data",
    "cd build && rm -rf ..",
    "rm -rf .",
    "rm -rf $TARGET/",
    "sudo -n rm -fr /var/lib",
    "FOO=1 rm -rf /srv",
    'bash -c "rm -rf /srv"',
    'echo "$(rm -rf /srv)"',
    "find . -name x | xargs rm -rf /srv",
    "echo hi\nrm -rf /srv",
    "git push --force",
    "git push -f origin main",
    "git push -uf origin main",
    "git push origin +main",
    "git -C repo push --force origin main",
    "cat <<EOF\ndon't\nEOF\nrm -rf /srv",
]
ALLOWED = [
    "rm /work/app/one-file.txt",
    "rm notes.txt",
    "rm -rf node_modules dist",
    "rm -rf /work/app/build",
    "rm -rf /tmp/scratch",
    "git push --force-with-lease origin feature",
    "git push origin feature",
    "git commit -m 'explain why rm -rf / is blocked'",
    "echo 'git push --force'",
    "grep -rf patterns.txt src",
    "cat <<EOF\ndon't worry\nEOF",
]


def run(script: str, stdin: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HERE / script)],
        input=stdin,
        capture_output=True,
        text=True,
        env={**os.environ, "CLAUDE_PROJECT_DIR": PROJECT},
        check=False,
    )


class GuardTest(unittest.TestCase):
    def test_blocked(self) -> None:
        for command in BLOCKED:
            with self.subTest(command=command):
                result = run("guard_destructive.py", json.dumps({"tool_input": {"command": command}}))
                self.assertEqual(result.returncode, 2, command)
                self.assertIn("Blocked:", result.stderr)

    def test_allowed(self) -> None:
        for command in ALLOWED:
            with self.subTest(command=command):
                result = run("guard_destructive.py", json.dumps({"tool_input": {"command": command}}))
                self.assertEqual(result.returncode, 0, f"{command}: {result.stderr}")

    def test_unreadable_input_fails_closed(self) -> None:
        self.assertEqual(run("guard_destructive.py", "not json").returncode, 2)


class FormatTest(unittest.TestCase):
    def test_never_interrupts(self) -> None:
        for stdin in ("not json", "{}", '{"tool_input": {"file_path": "/missing.ts"}}'):
            with self.subTest(stdin=stdin):
                self.assertEqual(run("format_on_write.py", stdin).returncode, 0)


if __name__ == "__main__":
    unittest.main()
