#!/usr/bin/env python3
"""Replace text in a .docx without losing formatting.

    python replace_text.py in.docx out.docx --set '{{name}}=Acme' --set '{{date}}=14 July'
    python replace_text.py in.docx out.docx --values values.json

Finds text that Word has split across several runs, and changes only the
characters that match: the replacement takes the formatting of the first
matched character, and everything around it keeps its own. Covers the body,
tables, text boxes, headers, footers, footnotes, and endnotes. Every other part
of the file is copied through unchanged.

Exits 1 and writes nothing if any key is not found, because an unfilled
placeholder in a finished document is the failure this exists to prevent.
Requires lxml, which python-docx already installs.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
TEXT_PARTS = re.compile(r"^word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$")


def paragraph_text_nodes(paragraph):
    """Text nodes of this paragraph, with None where a tab or line break sits.

    A text box nests paragraphs inside a paragraph. Those are visited as
    paragraphs of their own, so their text is skipped here.
    """
    nodes = []
    for node in paragraph.iter(f"{W}t", f"{W}tab", f"{W}br", f"{W}cr"):
        if next(node.iterancestors(f"{W}p")) is paragraph:
            # <w:tab> also defines tab stops in paragraph properties. Not text.
            if node.tag == f"{W}t":
                nodes.append(node)
            elif node.getparent().tag == f"{W}r":
                nodes.append(None)
    return nodes


def replace_in_paragraph(paragraph, pattern, values, counts) -> None:
    nodes = paragraph_text_nodes(paragraph)
    pieces = ["\n" if node is None else node.text or "" for node in nodes]
    matches = list(pattern.finditer("".join(pieces)))
    if not matches:
        return

    starts, position = [], 0
    for piece in pieces:
        starts.append(position)
        position += len(piece)

    # Right to left, so that earlier offsets stay valid as the text changes.
    for match in reversed(matches):
        inserted = False
        for i, node in enumerate(nodes):
            begin = max(match.start() - starts[i], 0)
            end = min(match.end() - starts[i], len(pieces[i]))
            if node is None or begin >= end:
                continue
            text = node.text or ""
            node.text = text[:begin] + ("" if inserted else values[match.group()]) + text[end:]
            node.set(XML_SPACE, "preserve")
            inserted = True
        counts[match.group()] += 1


def replace(source: Path, target: Path, values: dict[str, str]) -> dict[str, int]:
    """Write `target` if every key was found. Returns the count for each key."""
    if source.resolve() == target.resolve():
        raise ValueError("write to a new file, so the original survives a mistake")
    if not values or not all(values):
        raise ValueError("give at least one key, and no empty keys")

    # Longest first, so that {{name}} never wins over {{name_full}}-style overlaps.
    pattern = re.compile("|".join(re.escape(k) for k in sorted(values, key=len, reverse=True)))
    counts = dict.fromkeys(values, 0)
    parts = []

    with zipfile.ZipFile(source) as archive:
        for info in archive.infolist():
            data = archive.read(info)
            if TEXT_PARTS.match(info.filename):
                root = etree.fromstring(data)
                before = sum(counts.values())
                for paragraph in root.iter(f"{W}p"):
                    replace_in_paragraph(paragraph, pattern, values, counts)
                if sum(counts.values()) != before:
                    data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            parts.append((info, data))

    if all(counts.values()):
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for info, data in parts:
                archive.writestr(info, data)
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Replace text in a .docx without losing formatting.")
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--set", action="append", default=[], metavar="OLD=NEW")
    parser.add_argument("--values", type=Path, help="JSON object of old text to new text")
    args = parser.parse_args()

    values = {}
    if args.values:
        values.update({k: str(v) for k, v in json.loads(args.values.read_text(encoding="utf-8")).items()})
    for item in args.set:
        old, separator, new = item.partition("=")
        if not separator:
            parser.error(f"--set needs OLD=NEW, got {item!r}")
        values[old] = new

    try:
        counts = replace(args.source, args.target, values)
    except ValueError as error:
        parser.error(str(error))

    for key, count in counts.items():
        print(f"{count:>4}  {key}")
    missing = [key for key, count in counts.items() if not count]
    if missing:
        print(f"error: not found, nothing written: {', '.join(missing)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
