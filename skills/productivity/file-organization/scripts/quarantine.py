#!/usr/bin/env python3
"""Move files into a quarantine directory, with a manifest that undoes it.

    python quarantine.py duplicates ~/Downloads           # show the plan
    python quarantine.py duplicates ~/Downloads --apply   # carry it out
    python quarantine.py move ~/Downloads a.dmg b.pkg --apply
    python quarantine.py restore ~/Downloads/_quarantine/manifest.jsonl --apply

Nothing is ever deleted or overwritten, and nothing moves without --apply.
Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from collections import defaultdict
from pathlib import Path

QUARANTINE = "_quarantine"


def find_duplicates(root: Path) -> list[list[Path]]:
    """Groups of files with identical content. The newest in each comes first."""
    by_size: dict[int, list[Path]] = defaultdict(list)
    seen: set[tuple[int, int]] = set()

    for folder, subfolders, names in os.walk(root):  # does not follow directory links
        # Dot-directories (.git, .venv) hold files that only look redundant.
        subfolders[:] = [d for d in subfolders if d != QUARANTINE and not d.startswith(".")]
        for name in names:
            path = Path(folder, name)
            if path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
            # A hard link is the same file under a second name. Moving it frees nothing.
            if stat.st_size == 0 or (stat.st_dev, stat.st_ino) in seen:
                continue
            seen.add((stat.st_dev, stat.st_ino))
            by_size[stat.st_size].append(path)

    groups = []
    for same_size in by_size.values():
        if len(same_size) < 2:
            continue  # a unique size is a unique file, and no bytes were read
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for path in same_size:
            by_hash[digest(path)].append(path)
        for group in by_hash.values():
            if len(group) > 1:
                groups.append(sorted(group, key=lambda p: (-p.stat().st_mtime, str(p))))
    return groups


def digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "blake2b").hexdigest()


def quarantine(root: Path, paths: list[Path]) -> Path:
    """Move `paths` under root/_quarantine, keeping their relative layout."""
    root = root.resolve()
    store = root / QUARANTINE
    moves = []
    for path in paths:
        source = path.parent.resolve() / path.name  # resolve the folder, not a link itself
        if not source.is_relative_to(root) or source == root or source.is_relative_to(store):
            raise ValueError(f"not a file inside {root}: {path}")
        if not os.path.lexists(source):
            raise ValueError(f"does not exist: {path}")
        moves.append((source, unused(store / "files" / source.relative_to(root))))

    store.mkdir(exist_ok=True)
    manifest = store / "manifest.jsonl"
    with manifest.open("a", encoding="utf-8") as log:
        for source, target in moves:
            # Logged first: a crash then leaves an entry with nothing to restore,
            # which restore skips, and never a moved file with no record.
            log.write(json.dumps({"from": str(source), "to": str(target)}) + "\n")
            log.flush()
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(source, target)
    return manifest


def unused(path: Path) -> Path:
    candidate, n = path, 1
    while os.path.lexists(candidate):
        candidate = path.with_name(f"{path.stem}~{n}{path.suffix}")
        n += 1
    return candidate


def plan_restore(manifest: Path) -> tuple[list[tuple[Path, Path]], list[Path]]:
    """Moves that undo the manifest, and originals blocked by a newer file."""
    moves, blocked, planned = [], [], set()
    for line in reversed(manifest.read_text(encoding="utf-8").splitlines()):
        entry = json.loads(line)
        source, target = Path(entry["to"]), Path(entry["from"])
        if not os.path.lexists(source):
            continue  # already restored, or the user deleted it
        if os.path.lexists(target) or target in planned:
            blocked.append(target)
        else:
            planned.add(target)  # two versions of one path: the latest wins
            moves.append((source, target))
    return moves, blocked


def main() -> int:
    parser = argparse.ArgumentParser(description="Quarantine files, reversibly.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("duplicates", "move", "restore"):
        command = commands.add_parser(name)
        command.add_argument("manifest" if name == "restore" else "root", type=Path)
        if name == "move":
            command.add_argument("paths", type=Path, nargs="+", help="absolute, or relative to root")
        command.add_argument("--apply", action="store_true", help="do it; without this, only show the plan")
    args = parser.parse_args()

    if args.command == "restore":
        moves, blocked = plan_restore(args.manifest)
        for source, target in moves:
            print(f"restore  {target}")
            if args.apply:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(source, target)
        for target in blocked:
            print(f"BLOCKED  {target} exists again; its quarantined copy was left alone", file=sys.stderr)
        print(f"{len(moves)} file(s){'' if args.apply else ' would be'} restored, {len(blocked)} blocked")
        return 1 if blocked else 0

    if not args.root.is_dir():
        parser.error(f"not a directory: {args.root}")
    if args.command == "duplicates":
        paths = []
        for keep, *extras in find_duplicates(args.root):
            print(f"keep     {keep}")
            for path in extras:
                print(f"  move   {path}")
            paths += extras
    else:
        paths = [args.root / p for p in args.paths]
        for path in paths:
            print(f"move     {path}")

    size = sum(p.stat().st_size for p in paths if p.is_file())
    print(f"{len(paths)} file(s), {size / 1e6:,.1f} MB{'' if args.apply else ' would be'} moved")
    if args.apply and paths:
        try:
            print(f"undo with: restore {quarantine(args.root, paths)} --apply")
        except ValueError as error:
            parser.error(str(error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
