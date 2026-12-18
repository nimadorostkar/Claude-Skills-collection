# Changelog



All notable changes to this repository are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

A skill's guidance is an interface. Changing what a skill tells an agent to do is a breaking change for anyone whose workflow depends on it, and it is versioned as one.

## [Unreleased]

### Added

- **Packs: one install for one kind of work.** Eight plugins that draw skills from any category: `essentials`, `web-frontend`, `python-backend`, `node-backend`, `devops-sre`, `ai-engineering`, `data-engineering`, and `knowledge-work`. Each holds eight or nine skills, where installing the categories they draw from brings up to 31. `scripts/build_index.py` defines them and generates them into the marketplace, the README, and the catalog.
- **`scripts/install.py`**, an installer with no dependencies. It installs by pack, category, or skill name into Claude Code, the shared `.agents/skills` directory that Codex and others read, GitHub Copilot, or any directory. It copies or symlinks, and `--project` installs into the current repository. `--zip` packages skills for upload to claude.ai. `--uninstall` removes only links into the clone and unchanged copies, and `--dry-run` shows what would happen. `scripts/test_install.py` tests it in CI.
- **Two skills**, for gaps that no existing skill covered:
  - `authentication`: sessions or tokens, sign-in with OpenID Connect, passkeys, password reset, and the account-takeover paths through email linking, reset-link poisoning, and user enumeration.
  - `data-visualization`: choosing the chart for the question, honest axes, accessible color, and the matplotlib, seaborn, and plotly defaults that mislead.
- **Install instructions for other agents and for claude.ai**: the `npx skills` CLI, the directories each agent reads, and ZIP upload.
- `scripts/validate.py` checks that every pack names real skills, holds four to ten, and uses a name that no skill or category uses.

- **A new README**, with an animated chart of every skill, in light and dark, and a browser that lists each category's skills with its install line. `scripts/build_index.py` generates both, so they cannot drift.
- **Bundled scripts, each with tests that run in CI.**
  - `hooks`: `guard_destructive.py` blocks destructive commands, and `format_on_write.py` formats edited files.
  - `word-documents`: `replace_text.py` fills placeholders that Word has split across runs, without losing formatting.
  - `file-organization`: `quarantine.py` finds duplicates, moves files aside, and restores them from a manifest.
- `database-performance`: references for reading execution plans and for diagnosing locks.
- `scripts/validate.py` now rejects `python`, `json`, and `yaml` examples that do not parse, fences that are unclosed or have no language, and bundled files that the skill never mentions or names but does not ship. `scripts/test_validate.py` tests it.
- **Claude Code plugin marketplace.** `.claude-plugin/marketplace.json` publishes each category as a plugin: `/plugin install backend --marketplace nimadorostkar/Claude-Skills-collection`.
- `scripts/build_index.py`, which generates `docs/catalog.md`, `categories/*.md`, and the marketplace from the skills. CI fails if they are stale.
- Issue templates for a skill that does not trigger and for wrong guidance, and a pull request template with the before/after evidence checklist.

### Changed

- The marketplace lists the packs before the categories, and the README leads with them.
- `secure-coding` 1.1.0: its description points login, session, and sign-in design at the `authentication` skill.
- **Outdated guidance replaced**, in these skills among others:
  - `angular`: `OnPush` and zoneless are the defaults. `react-native`: FlashList 2 and the new architecture.
  - `pandas`: version 3 copy-on-write. `django`: 6.x constraints. `typescript` and `mcp-server`: Zod 4.
  - `terraform`: native S3 locking instead of DynamoDB. `aws-cdk`: `logGroup` instead of `logRetention`. `kubernetes`: the built-in `sleep` hook.
  - `secrets-management`: current `gitleaks` and `trufflehog` commands.
- CI actions are pinned by SHA, and CI runs the tests for the validator and the bundled scripts.
- **Every description now carries trigger phrasings and a boundary.** All 137 gain a `Trigger on "…"` sentence in the user's own words and, where a neighbour is confusable, `Do not use for … — see the … skill`, as `docs/standards.md` has always required. The first two sentences of each are unchanged.
- `scripts/validate.py` parses frontmatter as real YAML and now also checks name format and length, description length and placeholders, that every `see the … skill` boundary names a real skill, tag count and case, and links in the README, docs, category indexes, and examples.
- Installation instructions lead with the plugin route; clone URLs point at the actual repository.

### Fixed

- **Examples that caused the failure they warned about:**
  - `aws-serverless` marked an event processed before doing the work, so a failed event was lost on retry.
  - `cpp` closed a file handle twice after a move.
  - `ruby` and `spring-boot` could refund more than the order total.
  - `caching` could release a lock that another caller held.
  - `backtesting` shifted data between companies rather than between days.
  - `word-documents` removed a paragraph's formatting on replace.
  - `containers` had trailing comments, which Dockerfiles do not support.
  - `shell` had a cleanup trap that referred to a variable out of scope.
- **`supply-chain` ran `npx osv-scanner`, which is not Google's scanner.** That npm name belongs to a third party. It now uses the official action.
- **Numbers that did not match their own inputs**, in `quantitative-analysis`, `options-strategy`, `portfolio-review`, `trade-journal`, `product-analysis`, `brand-guidelines`, `system-design`, `simple-design`, `cloud-architecture`, and `aws-cost-optimization`.
- `diagrams`: the main sequence diagram did not render, because of a semicolon in a message.
- `categories/design.md` was stale, which failed the index check on `main`.
- `network-troubleshooting` had invalid YAML frontmatter — an unquoted `: ` in its description — so agents that parse frontmatter strictly could not load it.

## [1.0.0] — 2026-07-14

First public release. 137 skills across 17 categories, each following a single template and a single voice.

### Added

**Languages** (12) — Python, TypeScript, Go, Rust, Java/Kotlin, C#/.NET, C++, PHP, Ruby, Swift, SQL, Shell.

**Development** (13) — Code review, debugging, refactoring, bug-fix protocol, design patterns, system design, architecture decisions, legacy modernization, git workflow, repository exploration, domain modeling, simple design, CLI development.

**Backend** (11) — API design, GraphQL, microservices, event-driven architecture, realtime and WebSockets, caching, background jobs, FastAPI, Django, Spring Boot, NestJS.

**Frontend** (9) — React, Next.js, Vue, Angular, frontend architecture, design systems, accessibility, web performance, visual QA.

**Mobile** (4) — iOS, React Native, Flutter, mobile release.

**DevOps and Cloud** (13) — Kubernetes, Terraform, containers, CI/CD, observability, site reliability, incident response, chaos engineering, cloud architecture, AWS CDK, AWS serverless, AWS cost optimization, network troubleshooting.

**Data** (6) — PostgreSQL, database performance, data modeling, pandas, Spark, data quality.

**Security** (5) — Secure coding, security review, threat modeling, secrets management, supply chain.

**Testing** (6) — Test strategy, TDD, Playwright end-to-end, web application testing, performance testing, QA review.

**AI and LLM** (12) — Prompt engineering, context engineering, RAG, LLM evaluation, agent design, structured output, LLM integration, MCP servers, fine-tuning, ML pipelines, model selection, LLM cost optimization.

**Agent Tooling** (8) — Skill authoring, skill review, agent instructions, hooks, subagents, plugin development, agent memory, slash commands.

**Finance** (12) — Position sizing, risk management, technical analysis, market breadth, market regime, stock screening, backtesting, options strategy, portfolio review, earnings analysis, trade journal, quantitative analysis.

**Documents** (6) — Word documents, spreadsheets, presentations, PDF, diagrams, document conversion.

**Design** (5) — Visual design, brand guidelines, theming, generative art, UI review.

**Writing** (5) — Technical documentation, changelog, internal communications, long-form content, editing.

**Productivity** (5) — Deep research, fact-checking, meeting notes, file organization, web data extraction.

**Business** (5) — Competitive analysis, product analysis, user research, lead research, resume.

### Infrastructure

- A single nine-section template, enforced by `scripts/validate.py` in CI.
- Category indexes and a full catalog, generated from the skills themselves so they cannot drift.
- Authoring and standards documentation.
- Three worked examples showing skills in use end to end.

