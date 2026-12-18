#!/usr/bin/env python3
"""Tests for validate.py: each rule must actually fail on the mistake it names.

Run: python scripts/test_validate.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate

BODY = "\n\n".join(["# Demo", *(f"## {s}\n\nText." for s in validate.SECTIONS)])
FRONT = """---
name: demo
description: A description that is long enough to pass the minimum length check easily.
metadata:
  category: backend
  version: 1.0.0
  tags: [a, b, c]
---

"""


class ValidateTest(unittest.TestCase):
    def errors(self, extra="", files=None):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(validate, "ROOT", Path(tmp)):
            folder = Path(tmp, "skills/backend/demo")
            for name, text in (files or {}).items():
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text(text)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "SKILL.md").write_text(FRONT + BODY + "\n\n" + extra)
            return validate.check(folder / "SKILL.md", {"demo"})

    def assertOne(self, errors, text):
        self.assertEqual(len(errors), 1, errors)
        self.assertIn(text, errors[0])

    def test_a_correct_skill_passes(self):
        self.assertEqual(self.errors("```python\nx = 1\n```"), [])

    def test_syntax_errors_name_the_line_of_the_fence(self):
        line = (FRONT + BODY).count("\n") + 3
        self.assertOne(self.errors("```python\nx = = 1\n```"), f"SKILL.md:{line}: python example")
        self.assertOne(self.errors('```json\n{"a": 1,}\n```'), "json example")
        self.assertOne(self.errors("```yaml\na: 1\n- b\n```"), "yaml example")

    def test_yaml_with_custom_tags_passes(self):
        self.assertEqual(self.errors("```yaml\na: !GetAtt Queue.Arn\n---\nb: 2\n```"), [])

    def test_fences(self):
        self.assertOne(self.errors("```\nplain\n```"), "no language")
        self.assertOne(self.errors("```text\nnever closed"), "never closed")
        # Four backticks hold an example that contains three.
        self.assertEqual(self.errors("````markdown\n## Not a section\n```python\nx = (\n```\n````"), [])

    def test_bundled_files_and_references_must_agree(self):
        script = {"scripts/run.py": "x = 1\n"}
        self.assertOne(self.errors("", script), "never mentions it")
        self.assertEqual(self.errors("Run `scripts/run.py --now`.", script), [])
        self.assertOne(self.errors("`scripts/run.py` and `references/gone.md`", script), "references/gone.md")
        self.assertOne(self.errors("`scripts/run.py`", {"scripts/run.py": "x = (\n"}), "run.py")

    def test_paths_in_a_skill_that_ships_nothing_are_illustrations(self):
        self.assertEqual(self.errors("Put it in `references/plans.md`."), [])


class PacksTest(unittest.TestCase):
    KNOWN = {"a", "b", "c", "d", "e"}
    CATS = {"backend": ("Backend", "")}

    def errors(self, packs):
        return validate.check_packs(self.KNOWN, packs, self.CATS)

    def test_a_correct_pack_passes(self):
        self.assertEqual(self.errors({"starter": ("S", "", ["a", "b", "c", "d"])}), [])

    def test_each_rule(self):
        cases = {
            "do not exist": {"starter": ("S", "", ["a", "b", "c", "zzz"])},
            "twice": {"starter": ("S", "", ["a", "a", "b", "c"])},
            "a pack holds": {"starter": ("S", "", ["a", "b"])},
            "same name as a category": {"backend": ("B", "", ["a", "b", "c", "d"])},
            "same name as a skill": {"a": ("A", "", ["a", "b", "c", "d"])},
            "kebab-case": {"Starter_Pack": ("S", "", ["a", "b", "c", "d"])},
        }
        for text, packs in cases.items():
            with self.subTest(text):
                errors = self.errors(packs)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(text, errors[0])

    def test_the_real_packs_pass(self):
        known = {p.parent.name for p in validate.SKILLS.glob("*/*/SKILL.md")}
        self.assertEqual(validate.check_packs(known), [])


if __name__ == "__main__":
    unittest.main()
