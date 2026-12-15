#!/usr/bin/env python3
"""PostToolUse hook for Edit and Write: format the file that was just written.

Reads the hook payload as JSON on stdin and runs the formatter registered for
the file's extension. Formatting is a convenience, so a missing formatter or a
syntax error in the file never interrupts the session: this always exits 0.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

PRETTIER = ["npx", "--no-install", "prettier", "--write"]
FORMATTERS: dict[str, list[str]] = {
    **dict.fromkeys((".ts", ".tsx", ".js", ".jsx", ".css", ".json"), PRETTIER),
    ".py": ["ruff", "format", "--quiet"],
    ".go": ["gofmt", "-w"],
    ".rs": ["rustfmt"],
}


def main() -> int:
    try:
        path = json.load(sys.stdin)["tool_input"]["file_path"]
    except (ValueError, KeyError, TypeError):
        return 0
    formatter = FORMATTERS.get(os.path.splitext(path)[1])
    if formatter is None or not os.path.isfile(path) or shutil.which(formatter[0]) is None:
        return 0
    try:
        subprocess.run([*formatter, path], capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
