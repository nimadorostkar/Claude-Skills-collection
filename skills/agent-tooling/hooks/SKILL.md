---
name: hooks
description: Use when automating agent behavior with lifecycle hooks. Covers hook events, deterministic enforcement of rules the model should not be trusted to remember, and avoiding hooks that make an agent unusable. Trigger on "run prettier after every edit", "block rm -rf", "claude keeps forgetting to run tests". Do not use for guidance the agent should usually follow — see the agent-instructions skill; for a workflow run on demand, see the slash-commands skill.
metadata:
  category: agent-tooling
  version: 1.1.0
  tags: [hooks, automation, lifecycle, enforcement]
---

# Hooks

## Purpose

Enforce a rule deterministically rather than asking the model to remember it. A hook runs every time, regardless of the model's attention, its context, or its mood — which is exactly what a rule requires.

## When to Use

- A rule must hold every time: formatting, a forbidden command, a required check.
- The agent keeps forgetting an instruction despite it being in the instructions.
- Automating a step that should happen around every edit or command.
- Blocking a dangerous action before it executes.

## Capabilities

- Lifecycle events: before and after a tool call, on session start, on stop.
- Deterministic enforcement: formatting, linting, blocking.
- Injecting context at the right moment.
- Notification and logging.

## Inputs

- The rule and when it must apply.
- The event that should trigger it.
- What should happen when it fails: block, warn, or fix.

## Outputs

- Hook configuration that runs reliably.
- Rules enforced without depending on the model's memory.
- A fast hook — one that does not make the agent unpleasant to use.

## Workflow

1. **Identify the rule that keeps being broken** — If an instruction is in the instruction file and is still violated, it is a hook, not an instruction. Instructions are guidance; hooks are enforcement.
2. **Choose the event** — Before a tool call to block or validate; after one to format or verify; on session start to inject context.
3. **Make it fast** — A hook runs on every matching event. Two seconds on every file edit is a hostile environment. Under 500ms, or run it asynchronously.
4. **Fail informatively** — A hook that blocks must say why and what to do instead. A silent block is maddening and the model cannot recover from it.
5. **Prefer fixing over blocking** — A hook that formats the file is better than one that rejects the edit and demands the model format it.
6. **Test the hook itself** — A broken hook blocks everything, and the failure mode is confusing.

## Best Practices

- A rule the model must remember is a rule the model will eventually forget. If it matters, enforce it in a hook.
- Do not put slow operations in a synchronous hook. A full test suite on every edit is a way to make the agent unusable.
- Blocking hooks must explain themselves. `exit 2` with an explanatory message on stderr is what lets the model correct course.
- A crashing hook does not block. Any exit code other than 0 or 2, a missing interpreter, or a timeout lets the action proceed, so a guard fails open by default. Set `"onFailure": "block"` on every hook that enforces a policy.
- Read the payload from stdin. The tool name and its arguments arrive as JSON (`tool_input.file_path`, `tool_input.command`); they are not environment variables.
- Parse commands, do not pattern-match them. A regex for `rm -rf` misses `rm -r -f`, `cd x;rm -rf y`, and `bash -c "rm -rf /"`, and blocks a commit message that mentions it.
- Match narrowly. A hook that fires on every tool call, including reads, wastes time on operations it does not care about.
- Auto-formatting after an edit is the single most valuable hook: it removes an entire class of diff noise and lint failures for free.
- Guard against the destructive command (`rm -rf`, a force push, a production deploy) in a pre-tool hook. This is cheap insurance.

## Examples

**Format on write, and a guard that fails closed:**

This skill bundles both hooks. Copy them from `scripts/` into the project's `.claude/hooks/`, then register them in `.claude/settings.json`:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "python3",
            "args": ["${CLAUDE_PROJECT_DIR}/.claude/hooks/format_on_write.py"]
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3",
            "args": ["${CLAUDE_PROJECT_DIR}/.claude/hooks/guard_destructive.py"],
            "onFailure": "block"
          }
        ]
      }
    ]
  }
}
```

`scripts/format_on_write.py` formats each file the agent writes, so the diff is clean and the lint step never fails on formatting. It always exits 0: a missing formatter is not a reason to interrupt an edit.

`scripts/guard_destructive.py` blocks a recursive delete that can reach outside the project, and any force push other than `--force-with-lease`. The model receives the reason and the alternative, so it changes course rather than retrying:

```text
Blocked: force push is not permitted.
Use 'git push --force-with-lease' if you must rewrite a branch you own.
```

**Testing a hook the way the agent runs it — JSON on stdin, exit code out:**

```bash
echo '{"tool_input": {"command": "cd build && rm -r -f /opt/data"}}' |
  CLAUDE_PROJECT_DIR="$PWD" python3 .claude/hooks/guard_destructive.py
echo "exit: $?"   # 2
```

Run `scripts/test_hooks.py` after changing either script. Test what must be allowed as carefully as what must be blocked: a guard that rejects `rm -rf node_modules` is a guard someone removes.

## Notes

- Exit code 2 from a `PreToolUse` hook blocks the tool call and returns stderr to the model. Any other non-zero code is a hook error, and the tool call goes ahead.
- `onFailure` needs Claude Code 2.1.295 or later. On older versions a guard must catch its own errors and exit 2.
- A command guard prevents mistakes, not attacks. It cannot see what a script does once the script runs; use permissions and a sandbox for that.
- Hooks run with your credentials and permissions. A hook is arbitrary code executing on every matching event — review them as carefully as any other code with that reach.
- The instinct to add many hooks should be resisted. Each one is latency on every operation. Add the ones that prevent real, observed failures.
