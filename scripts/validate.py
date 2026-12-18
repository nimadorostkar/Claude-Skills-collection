#!/usr/bin/env python3

"""Validate every skill in the repository against the standard.

Checks the mechanical rules only. Whether a skill is any good is what review
is for.

    python scripts/validate.py            # validate everything
    python scripts/validate.py --quiet    # errors only

Exits non-zero if any check fails. Requires PyYAML (`pip install pyyaml`):
the frontmatter is parsed the way an agent parses it, so a description that
merely looks right but is not valid YAML is caught here rather than by a skill
that silently never loads.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import textwrap
from pathlib import Path
from typing import NamedTuple

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("error: PyYAML is required — pip install pyyaml")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_index import CATEGORIES, PACKS  # noqa: E402  (single source of truth)

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"

SECTIONS = [
    "Purpose",
    "When to Use",
    "Capabilities",
    "Inputs",
    "Outputs",
    "Workflow",
    "Best Practices",
    "Examples",
    "Notes",
]

NAME_FORMAT = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_MAX = 64
DESC_MIN, DESC_MAX = 60, 1024
TAGS_MIN, TAGS_MAX = 3, 6
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
# "see the data-modeling skill" — a boundary must point at a skill that exists.
SKILL_REF = re.compile(r"\bsee the ([a-z0-9-]+) skill\b")

FORBIDDEN = [
    (re.compile(r"\bTODO\b|\bFIXME\b|\bXXX\b"), "placeholder marker"),
    (re.compile(r"\badapted from\b|\bbased on the\b.*\brepo\b|\boriginal author\b", re.I),
     "attribution"),
    (re.compile(r"\bcoming soon\b|\bto be written\b|\bplaceholder text\b|\bTBD\b", re.I),
     "unfinished text"),
]

FENCE_OPEN = re.compile(r"^ {0,3}(`{3,})([^`]*)$")
BUNDLED_DIRS = ("scripts", "references", "assets")
# A backticked path, optionally with arguments: `scripts/replace_text.py in out`.
BUNDLED_REF = re.compile(rf"`((?:{'|'.join(BUNDLED_DIRS)})/[^\s`]+)")


class Block(NamedTuple):
    lang: str
    line: int
    code: str


def split_code(text: str) -> tuple[str, list[Block], int | None]:
    """Separate prose from fenced code, the way a Markdown renderer does.

    A fence closes only on a line of at least as many backticks, so a Markdown
    example that itself contains a fence must open with four. Returns the prose,
    the blocks, and the line of a fence that is never closed, if there is one.
    """
    prose: list[str] = []
    blocks: list[Block] = []
    fence, lang, start, code = "", "", 0, []

    for number, line in enumerate(text.splitlines(), 1):
        if fence:
            closing = line.strip()
            if len(closing) >= len(fence) and not closing.strip("`"):
                blocks.append(Block(lang, start, "\n".join(code) + "\n"))
                fence = ""
            else:
                code.append(line)
        elif m := FENCE_OPEN.match(line):
            fence, lang, start, code = m.group(1), m.group(2).strip(), number, []
        else:
            prose.append(line)

    return "\n".join(prose), blocks, start if fence else None


def strip_code(text: str) -> str:
    """Remove fenced code blocks. Their contents are illustrative — a `##` inside
    a Markdown example is not a section, and a relative link inside one is not a
    link the repository has to resolve."""
    return split_code(text)[0]


def check_syntax(block: Block) -> str | None:
    """The syntax error in a Python, JSON, or YAML example, if it has one."""
    try:
        if block.lang == "python":
            ast.parse(textwrap.dedent(block.code))
        elif block.lang == "json":
            json.loads(block.code)
        elif block.lang in ("yaml", "yml"):
            # Compose, not load: an example may use tags such as !GetAtt.
            list(yaml.compose_all(block.code, Loader=yaml.SafeLoader))
    except (SyntaxError, ValueError, yaml.YAMLError) as e:
        return " ".join(str(e).split())[:120]
    return None


def check_bundled(path: Path, prose: str, blocks: list[Block]) -> list[str]:
    """Files a skill ships and files it names must be the same set.

    A file the body never mentions is never read; a path that does not exist
    sends the agent looking for it.
    """
    rel, folder = path.relative_to(ROOT), path.parent
    shipped = [f for d in BUNDLED_DIRS for f in sorted((folder / d).rglob("*"))
               if f.is_file() and "__pycache__" not in f.parts and f.name != ".DS_Store"]
    if not shipped:
        return []  # any such path is an illustration, or belongs to the user's project

    errors = [f"{rel}: names `{ref}`, which does not exist"
              for ref in sorted(set(BUNDLED_REF.findall(prose))) if not (folder / ref).exists()]

    everything = prose + "".join(b.code for b in blocks)
    for file in shipped:
        name = file.relative_to(folder).as_posix()
        if name not in everything and not file.name.startswith("test_"):
            errors.append(f"{rel}: ships `{name}` but never mentions it")
        if file.suffix == ".py":
            try:
                ast.parse(file.read_text(encoding="utf-8"))
            except SyntaxError as e:
                errors.append(f"{file.relative_to(ROOT)}: {e}")
    return errors


EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF←-⇿⬀-⯿]"
)

LINK_RE = re.compile(r"\[[^\]]+\]\((?!https?://|#)([^)]+)\)")


def check(path: Path, known: set[str]) -> list[str]:
    errors: list[str] = []
    text = path.read_text(encoding="utf-8")
    rel = path.relative_to(ROOT)

    # --- frontmatter -------------------------------------------------------
    if not text.startswith("---\n"):
        return [f"{rel}: missing YAML frontmatter"]

    try:
        _, fm, body = text.split("---", 2)
    except ValueError:
        return [f"{rel}: malformed frontmatter delimiters"]

    try:
        meta = yaml.safe_load(fm)
    except yaml.YAMLError as e:
        line = str(e).splitlines()[0]
        return [f"{rel}: frontmatter is not valid YAML ({line}) — quote the value or remove the `: `"]
    if not isinstance(meta, dict):
        return [f"{rel}: frontmatter is not a mapping"]

    name = meta.get("name")
    if not isinstance(name, str):
        errors.append(f"{rel}: frontmatter has no `name`")
    else:
        if name != path.parent.name:
            errors.append(f"{rel}: name `{name}` does not match directory `{path.parent.name}`")
        if not NAME_FORMAT.match(name) or len(name) > NAME_MAX:
            errors.append(f"{rel}: name `{name}` must be lowercase kebab-case, at most {NAME_MAX} chars")

    desc = meta.get("description")
    if not isinstance(desc, str):
        errors.append(f"{rel}: frontmatter has no `description`")
    else:
        desc = " ".join(desc.split())
        if len(desc) < DESC_MIN:
            errors.append(f"{rel}: description is too short to trigger reliably ({len(desc)} chars)")
        if len(desc) > DESC_MAX:
            errors.append(f"{rel}: description exceeds {DESC_MAX} chars ({len(desc)}) and will be truncated")
        if "<" in desc or ">" in desc:
            errors.append(f"{rel}: description contains `<` or `>` — an unfilled template placeholder?")
        for ref in SKILL_REF.findall(desc):
            if ref not in known:
                errors.append(f"{rel}: description points at `{ref}`, which is not a skill")
            elif ref == name:
                errors.append(f"{rel}: description points at itself as its own boundary")

    md = meta.get("metadata") if isinstance(meta.get("metadata"), dict) else {}
    parent_cat = path.parent.parent.name
    cat = md.get("category")
    if not cat:
        errors.append(f"{rel}: frontmatter has no `metadata.category`")
    elif cat != parent_cat:
        errors.append(f"{rel}: category `{cat}` does not match directory `{parent_cat}`")
    if parent_cat not in CATEGORIES:
        errors.append(f"{rel}: `{parent_cat}` is not a known category (add it to scripts/build_index.py)")

    if not SEMVER.match(str(md.get("version", ""))):
        errors.append(f"{rel}: frontmatter has no valid `metadata.version` (semver)")

    tags = md.get("tags")
    if not isinstance(tags, list) or not TAGS_MIN <= len(tags) <= TAGS_MAX:
        errors.append(f"{rel}: `metadata.tags` must be a list of {TAGS_MIN}-{TAGS_MAX} tags")
    elif bad := [x for x in tags if not isinstance(x, str) or x != x.lower()]:
        errors.append(f"{rel}: tags must be lowercase strings: {bad}")

    prose, blocks, unclosed = split_code(body)
    offset = text[: len(text) - len(body)].count("\n")  # report lines of the file, not the body

    # --- code --------------------------------------------------------------
    if unclosed is not None:
        errors.append(f"{rel}:{unclosed + offset}: code fence is never closed")
    for block in blocks:
        where = f"{rel}:{block.line + offset}"
        if not block.lang:
            errors.append(f"{where}: code fence has no language (use `text` for plain output)")
        if problem := check_syntax(block):
            errors.append(f"{where}: {block.lang} example does not parse: {problem}")
    errors.extend(check_bundled(path, prose, blocks))

    # --- sections ----------------------------------------------------------
    found = re.findall(r"^## (.+)$", prose, re.M)
    if found != SECTIONS:
        missing = [s for s in SECTIONS if s not in found]
        extra = [s for s in found if s not in SECTIONS]
        if missing:
            errors.append(f"{rel}: missing section(s): {', '.join(missing)}")
        if extra:
            errors.append(f"{rel}: unexpected section(s): {', '.join(extra)}")
        if not missing and not extra:
            errors.append(f"{rel}: sections are out of order")

    if not re.search(r"^# .+$", prose, re.M):
        errors.append(f"{rel}: no H1 title")

    # --- content rules -----------------------------------------------------
    for pattern, label in FORBIDDEN:
        if m := pattern.search(prose):
            errors.append(f"{rel}: contains {label}: {m.group(0)!r}")

    if m := EMOJI.search(prose):
        errors.append(f"{rel}: contains emoji: {m.group(0)!r}")

    errors.extend(broken_links(path, prose))
    return errors


def broken_links(path: Path, prose: str) -> list[str]:
    rel = path.relative_to(ROOT)
    out = []
    for target in LINK_RE.findall(prose):
        target = target.split()[0]  # drop a link title: [x](path "title")
        if target.startswith("mailto:"):
            continue
        if not (path.parent / target.split("#")[0]).resolve().exists():
            out.append(f"{rel}: broken link -> {target}")
    return out


def check_docs() -> list[str]:
    """Every relative link in the non-skill Markdown must resolve too."""
    docs = [*ROOT.glob("*.md"), *ROOT.glob("docs/*.md"), *ROOT.glob("categories/*.md"),
            *ROOT.glob("examples/*.md"), *ROOT.glob("templates/*.md"), *ROOT.glob(".github/**/*.md")]
    errors = []
    for path in sorted(docs):
        if path.parent.name == "templates":
            continue  # the template is full of illustrative placeholders
        errors.extend(broken_links(path, strip_code(path.read_text(encoding="utf-8"))))
    return errors


PACK_MIN, PACK_MAX = 4, 10


def check_packs(known: set[str], packs=None, categories=None) -> list[str]:
    """Every pack names real skills, and is small enough to be worth installing.

    Pack, category, and skill names share one namespace, because install.py and
    the plugin marketplace accept any of them by name.
    """
    packs = PACKS if packs is None else packs
    categories = CATEGORIES if categories is None else categories
    errors = []
    for pack, (_, _, names) in packs.items():
        where = f"scripts/build_index.py: pack `{pack}`"
        if not NAME_FORMAT.match(pack):
            errors.append(f"{where}: name must be lowercase kebab-case")
        if pack in categories:
            errors.append(f"{where}: has the same name as a category")
        if pack in known:
            errors.append(f"{where}: has the same name as a skill")
        if missing := [n for n in names if n not in known]:
            errors.append(f"{where}: names skills that do not exist: {', '.join(missing)}")
        if dupes := sorted({n for n in names if names.count(n) > 1}):
            errors.append(f"{where}: lists a skill twice: {', '.join(dupes)}")
        if not PACK_MIN <= len(names) <= PACK_MAX:
            errors.append(f"{where}: has {len(names)} skills; a pack holds {PACK_MIN}-{PACK_MAX}")
    for cat in categories:
        if cat in known:
            errors.append(f"category `{cat}` has the same name as a skill")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    paths = sorted(SKILLS.glob("*/*/SKILL.md"))
    if not paths:
        print("error: no skills found", file=sys.stderr)
        return 1

    all_errors: list[str] = []
    names: dict[str, Path] = {}

    for path in paths:
        name = path.parent.name
        if name in names:
            all_errors.append(
                f"duplicate skill name `{name}`: "
                f"{names[name].relative_to(ROOT)} and {path.relative_to(ROOT)}"
            )
        names[name] = path

    for path in paths:
        all_errors.extend(check(path, set(names)))
    all_errors.extend(check_packs(set(names)))
    all_errors.extend(check_docs())

    if all_errors:
        for e in all_errors:
            print(f"FAIL  {e}", file=sys.stderr)
        print(f"\n{len(all_errors)} error(s) across {len(paths)} skills", file=sys.stderr)
        return 1

    if not args.quiet:
        by_cat: dict[str, int] = {}
        for p in paths:
            by_cat[p.parent.parent.name] = by_cat.get(p.parent.parent.name, 0) + 1
        for cat in sorted(by_cat):
            print(f"  {cat:<15} {by_cat[cat]:>3}")
        print(f"\nOK  {len(paths)} skills, {len(by_cat)} categories, {len(PACKS)} packs, 0 errors")

    return 0


if __name__ == "__main__":
    sys.exit(main())
