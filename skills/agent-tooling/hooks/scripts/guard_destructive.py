#!/usr/bin/env python3
"""PreToolUse hook for the Bash tool: block recursive deletes and force pushes.

Reads the hook payload as JSON on stdin. Exit 2 blocks the call and returns
stderr to the model; exit 0 makes no decision.

The command is tokenized, not pattern-matched, so `rm -r -f`, `cd x; rm -rf y`,
`sudo rm`, and `bash -c "rm -rf /"` are all seen. This is a guard against
mistakes, not a sandbox: a script that deletes files is not inspected.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile

SEPARATORS = set(";&|()\n")
WRAPPERS = {"sudo", "command", "nohup", "time", "exec", "xargs", "env", "builtin"}
SHELLS = {"sh", "bash", "zsh", "dash"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
FALLBACK = re.compile(
    r"(?:^|[;&|(\n])\s*(?:sudo\s+)?"
    r"(?:rm\s+(?:-\S+\s+)*-\w*[rR]|git\s+push\s[^;&|\n]*(?:--force(?!-with-lease)|\s-f\b))"
)


def simple_commands(command: str) -> list[list[str]]:
    """Split a shell command line into simple commands, each a list of words."""
    lexer = shlex.shlex(command.replace("\\\n", " "), posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    commands: list[list[str]] = [[]]
    for token in lexer:
        if token and set(token) <= SEPARATORS:
            commands.append([])
        else:
            commands[-1].append(token)
    return [words for words in commands if words]


def strip_wrappers(words: list[str]) -> list[str]:
    """Drop leading VAR=value assignments and wrappers such as sudo or xargs."""
    i = 0
    wrapped = False
    while i < len(words):
        word = words[i]
        if re.match(r"^\w+=", word):
            i += 1
        elif os.path.basename(word) in WRAPPERS:
            wrapped = True
            i += 1
        elif wrapped and word.startswith("-"):
            i += 1
        else:
            break
    return words[i:]


def is_protected(target: str, project: str) -> bool:
    """True when a recursive delete of target could reach outside the project."""
    if target in {".", "./", "*", "./*"} or target.startswith(("~", "$", "`")):
        return True
    path = os.path.normpath(os.path.join(project, target.rstrip("*") or "/"))
    if path == project:
        return True
    roots = [project, os.path.normpath(tempfile.gettempdir()), "/tmp", "/private/tmp"]
    return not any(path.startswith(root.rstrip("/") + "/") for root in roots)


def check_rm(args: list[str], project: str) -> str | None:
    flags = [a for a in args if a.startswith("-") and a != "--"]
    recursive = any(
        f == "--recursive" or (not f.startswith("--") and ("r" in f or "R" in f)) for f in flags
    )
    if not recursive:
        return None
    for target in (a for a in args if not a.startswith("-")):
        if is_protected(target, project):
            return (
                f"Blocked: recursive rm of '{target}' can delete files outside the project.\n"
                "Name a specific directory inside the project, or ask the user to run it."
            )
    return None


def check_git(args: list[str]) -> str | None:
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_OPTIONS_WITH_VALUE else 1
    if args[i : i + 1] != ["push"]:
        return None
    for arg in args[i + 1 :]:
        short = re.fullmatch(r"-[a-zA-Z]+", arg)
        if arg == "--force" or (short and "f" in arg) or arg.startswith("+"):
            return (
                "Blocked: force push is not permitted.\n"
                "Use 'git push --force-with-lease' if you must rewrite a branch you own."
            )
    return None


def check(command: str, project: str, depth: int = 0) -> str | None:
    """Return the reason to block, or None."""
    if depth > 5:
        return "Blocked: the command is nested too deeply to check."
    try:
        commands = simple_commands(command)
    except ValueError:  # unbalanced quotes, usually prose in a heredoc
        if FALLBACK.search(command):
            return (
                "Blocked: this command could not be parsed and appears to contain a "
                "recursive delete or a force push.\nRun that part as its own command."
            )
        return None
    for raw in commands:
        for word in raw:
            for inner in re.findall(r"\$\((.*)\)|`([^`]*)`", word, re.DOTALL):
                if reason := check(inner[0] or inner[1], project, depth + 1):
                    return reason
        words = strip_wrappers(raw)
        if not words:
            continue
        name, args = os.path.basename(words[0]), words[1:]
        reason = None
        if name == "rm":
            reason = check_rm(args, project)
        elif name == "git":
            reason = check_git(args)
        elif name in SHELLS:
            for i, arg in enumerate(args[:-1]):
                if re.fullmatch(r"-\w*c", arg):
                    reason = check(args[i + 1], project, depth + 1)
                    break
        if reason:
            return reason
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        command = payload["tool_input"]["command"]
    except (ValueError, KeyError, TypeError) as error:
        print(f"Blocked: the guard hook could not read its input ({error!r}).", file=sys.stderr)
        return 2
    project = os.path.normpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    reason = check(command, project)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
