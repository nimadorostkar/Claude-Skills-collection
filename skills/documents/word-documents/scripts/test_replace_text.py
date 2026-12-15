#!/usr/bin/env python3
"""Tests for replace_text.py. Run: python test_replace_text.py (needs python-docx)."""

import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parent))
from replace_text import replace


class ReplaceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "in.docx"
        self.target = Path(folder.name) / "out.docx"

    def test_split_runs_keep_the_formatting_around_them(self):
        doc = Document()
        p = doc.add_paragraph()
        p.add_run("Dear ").italic = True
        p.add_run("{{na").bold = True
        p.add_run("me")
        p.add_run("}}, welcome")
        p.add_run(" back").underline = True
        doc.save(self.source)

        self.assertEqual(replace(self.source, self.target, {"{{name}}": "Acme & Co <x>"}), {"{{name}}": 1})
        runs = Document(self.target).paragraphs[0].runs
        self.assertEqual([r.text for r in runs], ["Dear ", "Acme & Co <x>", "", ", welcome", " back"])
        self.assertTrue(runs[0].italic and runs[1].bold and runs[4].underline)
        self.assertFalse(runs[3].bold)

    def test_tables_headers_and_repeated_matches(self):
        doc = Document()
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "x and x"
        doc.sections[0].header.paragraphs[0].text = "x"
        doc.save(self.source)

        self.assertEqual(replace(self.source, self.target, {"x": "longer"}), {"x": 3})
        out = Document(self.target)
        self.assertEqual(out.tables[0].cell(0, 0).text, "longer and longer")
        self.assertEqual(out.sections[0].header.paragraphs[0].text, "longer")

    def test_replacements_are_not_replaced_again(self):
        doc = Document()
        doc.add_paragraph("a b")
        doc.save(self.source)
        replace(self.source, self.target, {"a": "b", "b": "a"})
        self.assertEqual(Document(self.target).paragraphs[0].text, "b a")

    def test_does_not_match_across_a_line_break(self):
        doc = Document()
        doc.add_paragraph("ab\ncd")
        doc.save(self.source)
        self.assertEqual(replace(self.source, self.target, {"bc": "x"}), {"bc": 0})

    def test_missing_key_writes_nothing(self):
        doc = Document()
        doc.add_paragraph("{{name}}")
        doc.save(self.source)
        counts = replace(self.source, self.target, {"{{name}}": "A", "{{date}}": "B"})
        self.assertEqual(counts["{{date}}"], 0)
        self.assertFalse(self.target.exists())

    def test_refuses_to_overwrite_the_source(self):
        Document().save(self.source)
        with self.assertRaises(ValueError):
            replace(self.source, self.source, {"a": "b"})


if __name__ == "__main__":
    unittest.main()
