# Assets

Images, diagrams, and other binary artifacts referenced by the documentation.

- `hero-light.svg` and `hero-dark.svg`: the chart at the top of the README, one block per skill. `scripts/build_index.py` draws them. To change the example prompts or the colours, edit `scripts/hero.py`.
- `wordmark.svg`: the title as outlines, set in Bricolage Grotesque ExtraBold (SIL Open Font License 1.1), because GitHub does not load web fonts inside an image.

Skills themselves are text-only by design: an image cannot be loaded into an agent's context usefully, and a skill that depends on one is a skill that does not work. Anything visual a skill needs to convey belongs in a Mermaid diagram or an ASCII figure inside the `SKILL.md`.
