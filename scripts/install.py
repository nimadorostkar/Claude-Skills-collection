#!/usr/bin/env python3
"""Install skills from this repository into any agent, or package them for claude.ai.

Name a pack, a category, or skills. Names share one namespace, so any mix works.

    python3 scripts/install.py --list                        # what there is
    python3 scripts/install.py web-frontend                  # a pack, into ~/.claude/skills
    python3 scripts/install.py rag postgres --project        # two skills, into ./.claude/skills
    python3 scripts/install.py backend --link                # symlinks: `git pull` updates them
    python3 scripts/install.py essentials --agent agents     # ~/.agents/skills (Codex and others)
    python3 scripts/install.py essentials --agent copilot --project   # ./.github/skills
    python3 scripts/install.py rag --dest path/to/skills     # any directory
    python3 scripts/install.py rag --zip ~/Downloads         # rag.zip, to upload to claude.ai
    python3 scripts/install.py web-frontend --uninstall      # remove what this installed

Standard library only. An existing directory is never replaced without --force,
and --uninstall removes only links into this repository and unmodified copies.
"""

from __future__ import annotations

import argparse
import difflib
import filecmp
import json
import shutil
import sys
import textwrap
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# agent -> (personal directory, project directory)
AGENTS = {
    "claude": ("~/.claude/skills", ".claude/skills"),    # Claude Code
    "agents": ("~/.agents/skills", ".agents/skills"),    # Codex, and agents that read the shared directory
    "copilot": ("~/.copilot/skills", ".github/skills"),  # GitHub Copilot
}

IGNORE = ("__pycache__", "*.pyc", ".DS_Store")


def catalog() -> tuple[dict[str, Path], dict[str, list[str]], dict[str, list[str]]]:
    """Skills by name, and the packs and categories that group them.

    The groups come from the generated marketplace, so the installer and the
    Claude Code plugins can never disagree about what a pack contains.
    """
    skills = {p.parent.name: p.parent for p in sorted(ROOT.glob("skills/*/*/SKILL.md"))}
    packs: dict[str, list[str]] = {}
    categories: dict[str, list[str]] = {}
    marketplace = ROOT / ".claude-plugin" / "marketplace.json"
    for plugin in json.loads(marketplace.read_text(encoding="utf-8"))["plugins"]:
        group = packs if plugin.get("category") == "pack" else categories
        group[plugin["name"]] = [Path(s).name for s in plugin["skills"]]
    return skills, packs, categories


def resolve(names: list[str], skills, packs, categories) -> tuple[list[str], list[str]]:
    """Expand packs and categories into skill names, in order, without repeats."""
    chosen: list[str] = []
    unknown: list[str] = []
    for name in names:
        expanded = packs.get(name) or categories.get(name) or ([name] if name in skills else None)
        if expanded is None:
            unknown.append(name)
            continue
        chosen += [s for s in expanded if s not in chosen]
    return chosen, unknown


def same_tree(a: Path, b: Path) -> bool:
    """True if two skill directories hold the same files with the same contents."""
    cmp = filecmp.dircmp(a, b, ignore=["__pycache__", ".DS_Store"])
    if cmp.left_only or cmp.right_only or cmp.funny_files:
        return False
    _, mismatch, errors = filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)
    if mismatch or errors:
        return False
    return all(same_tree(a / d, b / d) for d in cmp.common_dirs)


def links_to(path: Path, target: Path) -> bool:
    return path.is_symlink() and path.resolve() == target.resolve()


def remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    else:
        shutil.rmtree(path)


# Each action returns (succeeded, what happened).

def install(src: Path, dst: Path, link: bool, force: bool, dry: bool) -> tuple[bool, str]:
    if link and links_to(dst, src):
        return True, "already linked"
    if dst.exists() or dst.is_symlink():
        if not force:
            return False, "exists, skipped (--force replaces it)"
        if not dry:
            remove(dst)
    if not dry:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if link:
            dst.symlink_to(src, target_is_directory=True)
        else:
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*IGNORE))
    return True, "linked" if link else "copied"


def uninstall(src: Path, dst: Path, force: bool, dry: bool) -> tuple[bool, str]:
    if not (dst.exists() or dst.is_symlink()):
        return False, "not installed"
    if dst.is_symlink() and not links_to(dst, src) and not force:
        return False, "links elsewhere, kept (--force removes it)"
    if not dst.is_symlink() and dst.is_dir() and not same_tree(src, dst) and not force:
        return False, "changed since install, kept (--force removes it)"
    if not dry:
        remove(dst)
    return True, "removed"


def package(src: Path, out_dir: Path, dry: bool) -> tuple[bool, str]:
    """A ZIP with the skill's folder at its root, the layout claude.ai expects."""
    target = out_dir / f"{src.name}.zip"
    if not dry:
        out_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(src.rglob("*")):
                if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc" and f.name != ".DS_Store":
                    zf.write(f, Path(src.name, f.relative_to(src)).as_posix())
    return True, f"packaged as {target}"


def destination(args) -> Path:
    if args.dest:
        return Path(args.dest).expanduser()
    personal, project = AGENTS[args.agent]
    return (Path.cwd() / project) if args.project else Path(personal).expanduser()


def show(packs, categories) -> None:
    for title, group in (("Packs", packs), ("Categories", categories)):
        print(f"{title}\n")
        for name, members in group.items():
            body = textwrap.fill(", ".join(members), width=100,
                                 initial_indent=f"  {name:<18}{len(members):>3}  ",
                                 subsequent_indent=" " * 25, break_on_hyphens=False)
            print(body)
        print()
    print("Install any of them by name, or name single skills. --help shows the options.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install skills by pack, category, or name.",
        epilog="Examples are at the top of this file. Run with --list to see every name.")
    parser.add_argument("names", nargs="*", help="packs, categories, or skills")
    parser.add_argument("--list", action="store_true", help="list packs and categories, then exit")
    parser.add_argument("--agent", choices=AGENTS, default="claude",
                        help="where the agent looks: claude (default), agents (Codex and others "
                             "that read .agents/skills), or copilot")
    parser.add_argument("--project", action="store_true",
                        help="install into this directory's project, not your home directory")
    parser.add_argument("--dest", help="install into this directory instead")
    parser.add_argument("--link", action="store_true",
                        help="symlink instead of copying, so `git pull` updates the skills")
    parser.add_argument("--zip", metavar="DIR", help="write one ZIP per skill into DIR, for claude.ai")
    parser.add_argument("--uninstall", action="store_true", help="remove the named skills")
    parser.add_argument("--force", action="store_true", help="replace or remove even what was changed")
    parser.add_argument("--dry-run", action="store_true", help="say what would happen, change nothing")
    args = parser.parse_args(argv)

    skills, packs, categories = catalog()
    if args.list:
        show(packs, categories)
        return 0
    if not args.names:
        parser.print_usage(sys.stderr)
        print("error: name a pack, category, or skill (see --list)", file=sys.stderr)
        return 2
    if args.zip and (args.uninstall or args.link):
        print("error: --zip packages skills; it does not combine with --uninstall or --link", file=sys.stderr)
        return 2

    chosen, unknown = resolve(args.names, skills, packs, categories)
    for name in unknown:
        close = difflib.get_close_matches(name, [*packs, *categories, *skills], n=3)
        hint = f" Did you mean: {', '.join(close)}?" if close else ""
        print(f"error: no pack, category, or skill named `{name}`.{hint}", file=sys.stderr)
    if unknown:
        return 1

    dest = Path(args.zip).expanduser() if args.zip else destination(args)
    done = 0
    for name in chosen:
        src, dst = skills[name], dest / name
        if args.zip:
            ok, result = package(src, dest, args.dry_run)
        elif args.uninstall:
            ok, result = uninstall(src, dst, args.force, args.dry_run)
        else:
            ok, result = install(src, dst, args.link, args.force, args.dry_run)
        done += ok
        print(f"  {name:<26} {result}")

    verb = "Would change" if args.dry_run else "Done"
    print(f"\n{verb}: {done} of {len(chosen)} skill(s), in {dest}")
    if args.zip and not args.dry_run:
        print("Upload each ZIP in claude.ai: Settings > Capabilities > Skills.")
    elif not args.uninstall and not args.dry_run and done:
        print("Start a new session to load them. They load on their own when a request matches.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
