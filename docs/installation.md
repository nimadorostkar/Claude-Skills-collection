# Installation

Skills are directories containing a `SKILL.md`. Installing one means putting that directory where your agent looks for skills.

## Claude Code

### As plugins (recommended)

The marketplace publishes two kinds of plugin. Pick whichever fits; do not install a pack and the categories it draws from, or the shared skills load twice.

**A pack** is the eight or nine skills one kind of work needs, drawn from any category:

```
/plugin install web-frontend --marketplace nimadorostkar/Claude-Skills-collection
```

The packs are `essentials`, `web-frontend`, `python-backend`, `node-backend`, `devops-sre`, `ai-engineering`, `data-engineering`, and `knowledge-work`. [The README](../README.md#install) lists what each contains.

**A category** is every skill in one directory of this repository:

```
/plugin install backend --marketplace nimadorostkar/Claude-Skills-collection
```

The category plugins are named after the directories: `languages`, `development`, `backend`, `frontend`, `mobile`, `devops`, `data`, `security`, `testing`, `ai`, `agent-tooling`, `finance`, `documents`, `design`, `writing`, `productivity`, `business`.

On Claude Code older than 2.1.275, add the marketplace first, then install by name:

```
/plugin marketplace add nimadorostkar/Claude-Skills-collection
/plugin install backend@claude-skills
```

From a terminal, the same install is `claude plugin install backend --marketplace nimadorostkar/Claude-Skills-collection`. Add `--scope project` to record it in the repository's settings for everyone who works there.

Skills load on their own when a request matches their description. To call one directly, type its plugin and name: `/backend:api-design`.

### With the installer

`scripts/install.py` copies or links skills by pack, category, or name. It needs Python 3 and nothing else:

```bash
git clone https://github.com/nimadorostkar/Claude-Skills-collection.git ~/claude-skills
python3 ~/claude-skills/scripts/install.py --list                   # every pack, category, and skill
python3 ~/claude-skills/scripts/install.py rag postgres             # two skills, into ~/.claude/skills
python3 ~/claude-skills/scripts/install.py web-frontend             # a pack
python3 ~/claude-skills/scripts/install.py backend --link           # symlinks: git pull keeps them current
python3 ~/claude-skills/scripts/install.py backend --dry-run        # say what would happen, change nothing
```

It never replaces an existing directory unless you pass `--force`.

### By hand

A skill is a directory. Copy one, or symlink a category so `git pull` keeps it current:

```bash
mkdir -p ~/.claude/skills
cp -r ~/claude-skills/skills/ai/rag ~/.claude/skills/
ln -s ~/claude-skills/skills/backend/* ~/.claude/skills/
```

Installing everything is possible and usually not what you want. Every skill's `description` is loaded into context so the agent can decide whether to read the body, and that cost is paid in every session. Start with a pack, and add skills when you find yourself wanting them.

## Project-scoped

Skills committed to a repository apply to everyone who works in it, and are versioned with the code. Run the installer from inside the repository:

```bash
cd your-project
python3 ~/claude-skills/scripts/install.py test-strategy code-review --project
git add .claude/skills
git commit -m "Add shared team skills"
```

This is the right place for skills that encode how *your team* works. Project-scoped skills take precedence over personal ones of the same name.

## Verifying

Ask the agent something that should trigger the skill, and check that it loads:

```
> this query is slow, here's the EXPLAIN output
```

If it does not load, the description is not matching your phrasing. That is a bug — [open an issue](https://github.com/nimadorostkar/Claude-Skills-collection/issues) with the exact phrasing you used.

## Other agents

The skills follow the open Agent Skills format: a directory with a `SKILL.md` whose frontmatter has a `name`, a `description`, and a `metadata` map. Agents that support skills load them unchanged.

**With the `skills` CLI.** [vercel-labs/skills](https://github.com/vercel-labs/skills) installs from this repository into most agents that support skills, and knows where each one looks. It needs Node.js 22.20 or later:

```bash
npx skills add nimadorostkar/Claude-Skills-collection --list
npx skills add nimadorostkar/Claude-Skills-collection --skill rag --skill postgres
npx skills add nimadorostkar/Claude-Skills-collection --skill rag -a codex -g    # one agent, user-wide
```

It is a third-party tool. Read what it will install before you confirm.

**With the installer in this repository.** `--agent` picks the directory:

| Agent | `--agent` | Personal | With `--project` |
| --- | --- | --- | --- |
| Claude Code | `claude` (default) | `~/.claude/skills` | `.claude/skills` |
| Codex, and other agents that read the shared directory | `agents` | `~/.agents/skills` | `.agents/skills` |
| GitHub Copilot | `copilot` | `~/.copilot/skills` | `.github/skills` |

```bash
python3 ~/claude-skills/scripts/install.py essentials --agent agents
cd your-project && python3 ~/claude-skills/scripts/install.py essentials --agent copilot --project
```

For any other agent, pass the directory it reads with `--dest`.

**Agents without skill support.** The `SKILL.md` body is a self-contained briefing. Inject the relevant one into the system prompt, or expose the library as a retrieval tool the agent can search:

```python
# The description field is the retrieval target. It is written to be matched
# against a user's own phrasing, which is exactly what you want here.
skills = [parse_frontmatter(p) for p in Path("skills").glob("*/*/SKILL.md")]
index = embed([s["description"] for s in skills])

def load_skill(user_request: str) -> str | None:
    match, score = nearest(index, embed(user_request))
    return skills[match]["body"] if score > THRESHOLD else None
```

**As documentation.** The skills are readable on their own. [docs/catalog.md](catalog.md) links every one.

## claude.ai and Claude Desktop

Upload skills as ZIP files in **Settings > Capabilities > Skills**. Each ZIP must hold the skill's folder at its root, which the installer does for you:

```bash
python3 ~/claude-skills/scripts/install.py rag data-visualization --zip ~/Downloads
```

Skills there need code execution turned on. Upload only the ones you will use: descriptions cost context there too.

## Updating

```bash
cd ~/claude-skills && git pull                   # a clone
```

```
/plugin marketplace update claude-skills
```

The first updates a clone, and every skill linked from it. The second updates plugins, from inside Claude Code.

Symlinked skills update immediately. Copied skills do not — re-copy them, or use symlinks.

Check [CHANGELOG.md](../CHANGELOG.md) before updating across a major version. A change to a skill's *guidance* is a breaking change for any workflow built on it, and it is versioned as one.

## Removing

```bash
python3 ~/claude-skills/scripts/install.py rag postgres --uninstall
```

The installer removes links into the clone and copies you have not changed. It keeps a copy you edited unless you add `--force`. A plugin is removed with `/plugin uninstall backend@claude-skills`.
