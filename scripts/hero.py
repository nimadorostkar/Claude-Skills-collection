"""Draw the README hero: a chart of every skill, with example prompts on top.

Each block is one skill, stacked by category in catalog order, so the picture
is redrawn whenever a skill is added. build_index.py writes the two files.

GitHub shows an SVG as an image, which rules out scripts and web fonts. So the
wordmark is outlines, the motion is CSS, and the light and dark versions are
separate files that the README picks between with <picture>.
"""

from __future__ import annotations

import math
import re
from html import escape
from pathlib import Path

WORDMARK = Path(__file__).resolve().parent.parent / "assets" / "wordmark.svg"

# What the user says, the skills that load, and what came of it. Each is a
# worked session in examples/. The first one is the still frame.
SCENES = [
    ("this endpoint takes 3 seconds", ["database-performance", "postgres"], "3,184 ms down to 1.8 ms"),
    ("our RAG system keeps hallucinating", ["rag", "llm-evaluation"], "37 failures down to 9"),
    ("review this pull request", ["code-review", "secure-coding"], "a data leak the scanners missed"),
]

LABELS = {
    "languages": "Lang", "development": "Dev", "backend": "Back", "frontend": "Front",
    "mobile": "Mobile", "devops": "Ops", "data": "Data", "security": "Sec",
    "testing": "Test", "ai": "AI", "agent-tooling": "Agent", "finance": "Fin",
    "documents": "Docs", "design": "Design", "writing": "Write",
    "productivity": "Prod", "business": "Biz",
}

THEMES = {
    "light": dict(panel="#f3f6fb", edge="#d5dde9", ink="#14213a", muted="#53617a", field="#ffffff",
                  rest=(0.86, 0.055), lit=(0.56, 0.19)),
    "dark": dict(panel="#0f1726", edge="#26324a", ink="#eef3fc", muted="#9aa8c2", field="#18233a",
                 rest=(0.39, 0.06), lit=(0.80, 0.155)),
}

WIDTH, HEIGHT, PAD = 1200, 684, 56
BLOCK, ROW, FLOOR = 17, 20, 628        # block height, row pitch, baseline of the chart
SECONDS, REPEATS = 6, 3                # per scene; then it stops on the first
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def oklch(lightness: float, chroma: float, hue: float) -> str:
    """OKLCH to hex, so that every category is equally bright whatever its hue."""
    a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
    l = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    rgb = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
           -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
           -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
    gamma = [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in (max(0, v) for v in rgb)]
    return "#" + "".join(f"{round(min(1, v) * 255):02x}" for v in gamma)


def mono(x: float, y: float, size: int, text: str, fill: str, extra: str = "") -> str:
    """Monospaced text held to one width, whichever font the reader has."""
    return (f'<text x="{x:g}" y="{y:g}" font-family="{MONO}" font-size="{size}" fill="{fill}" '
            f'textLength="{len(text) * size * 0.6:.0f}" {extra}>{escape(text)}</text>')


def animation() -> str:
    """Keyframes for each scene: show it, type the prompt, then light the blocks."""
    share, css = 100 / len(SCENES), []
    for i, (prompt, _, _) in enumerate(SCENES):
        start, end = i * share, (i + 1) * share
        typed, lit = start + share * 0.24, start + share * 0.30
        if i == 0:
            show = f"0%,{end - 1:.1f}%{{opacity:1}}{end:.1f}%,99%{{opacity:0}}100%{{opacity:1}}"
        else:
            show = f"0%,{start - 0.01:.2f}%{{opacity:0}}{start:.2f}%,{end - 1:.1f}%{{opacity:1}}{end:.1f}%,100%{{opacity:0}}"
        css += [
            f"@keyframes show{i}{{{show}}}",
            f"@keyframes type{i}{{0%,{start:.2f}%{{transform:scaleX(1);animation-timing-function:steps({len(prompt)})}}"
            f"{typed:.2f}%,100%{{transform:scaleX(0)}}}}",
            f"@keyframes light{i}{{0%,{typed:.2f}%{{opacity:0}}{lit:.2f}%,100%{{opacity:1}}}}",
            f".show{i}{{animation-name:show{i}}}.type{i}{{animation-name:type{i}}}.light{i}{{animation-name:light{i}}}",
        ]
    return "".join(css)


def render(by_cat: dict[str, list[dict]], theme: str) -> str:
    t = THEMES[theme]
    total = sum(len(skills) for skills in by_cat.values())
    pitch = (WIDTH - 2 * PAD) / len(by_cat)
    hue = {cat: 25 + 325 * i / len(by_cat) for i, cat in enumerate(by_cat)}
    place = {
        skill["name"]: (PAD + col * pitch + 3, FLOOR - (row + 1) * ROW, cat)
        for col, (cat, skills) in enumerate(by_cat.items())
        for row, skill in enumerate(skills)
    }

    def block(name: str, tone: str) -> str:
        x, y, cat = place[name]
        return f'<rect x="{x:.1f}" y="{y}" width="{pitch - 6:.1f}" height="{BLOCK}" rx="3" fill="{oklch(*t[tone], hue[cat])}"/>'

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-label="Claude Skills: {total} skills in {len(by_cat)} categories">',
        "<style>.move{animation-duration:%ds;animation-iteration-count:%d;animation-timing-function:linear}"
        ".cover{transform:scaleX(0);transform-box:fill-box;transform-origin:right}%s"
        "@media (prefers-reduced-motion:reduce){.move{animation:none}}</style>"
        % (SECONDS * len(SCENES), REPEATS, animation()),
        f'<rect x="1" y="1" width="{WIDTH - 2}" height="{HEIGHT - 2}" rx="18" fill="{t["panel"]}" stroke="{t["edge"]}" stroke-width="2"/>',
        f'<path transform="translate({PAD - 4} 130) scale(1.08)" fill="{t["ink"]}" '
        f'd="{re.search(r" d=.([^ ].*?)\"", WORDMARK.read_text()).group(1)}"/>',
        f'<text x="{PAD}" y="182" font-family="{SANS}" font-size="27" fill="{t["muted"]}">'
        f"{total} skills for your coding agent. Describe the problem, and the right ones load.</text>",
        f'<rect x="{PAD}" y="212" width="{WIDTH - 2 * PAD}" height="64" rx="10" fill="{t["field"]}" stroke="{t["edge"]}" stroke-width="2"/>',
        mono(PAD + 22, 253, 27, ">", t["muted"]),
    ]
    out += [block(name, "rest") for name in place]
    for col, cat in enumerate(by_cat):
        out.append(mono(PAD + (col + 0.5) * pitch, FLOOR + 27, 16, LABELS.get(cat, cat[:6].title()), t["muted"], 'text-anchor="middle"'))

    for i, (prompt, names, outcome) in enumerate(SCENES):
        out.append(f'<g class="move show{i}" opacity="{1 if i == 0 else 0}">')
        out.append(mono(PAD + 54, 253, 27, prompt, t["ink"]))
        out.append(f'<rect class="move cover type{i}" x="{PAD + 50}" y="220" width="{len(prompt) * 16.2 + 10:.0f}" height="48" fill="{t["field"]}"/>')
        out.append(f'<g class="move light{i}">')
        x = PAD
        for name in names:
            width = len(name) * 13.2 + 56
            colour = oklch(*t["lit"], hue[place[name][2]])
            out.append(f'<rect x="{x:.1f}" y="298" width="{width:.1f}" height="44" rx="8" fill="none" stroke="{colour}" stroke-width="2"/>'
                       f'<rect x="{x + 16:.1f}" y="313" width="14" height="14" rx="3" fill="{colour}"/>')
            out.append(mono(x + 40, 327, 22, name, t["ink"]))
            out.append(block(name, "lit"))
            x += width + 14
        out.append(f'<text x="{x + 10:.1f}" y="328" font-family="{SANS}" font-size="24" font-weight="600" fill="{t["ink"]}">{escape(outcome)}</text>')
        out.append("</g></g>")
    return "\n".join([*out, "</svg>"]) + "\n"
