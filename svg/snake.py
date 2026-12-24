"""Draws the README's rules and frames with a lego snake crawling on them. Run: python svg/snake.py

GitHub allows nothing on top of its own borders, so the README uses these drawn ones instead.
The metrics workflow runs this daily to put the fresh charts into the frames.
"""
import base64
import re
from pathlib import Path

SVG = Path(__file__).parent
BRICK, SPEED = 14, 110  # block size and speed, in px and px/s
EDGE = 10  # room around a border for the snake to stick out
CORAL, TEAL = ("#f8654a", "#ff967f", "#b83c25"), ("#00be9e", "#55d2b9", "#007f69")

# Keep in step with the alt text of the About frame in README.md
ABOUT = [
    "🎓 Bachelor of Software Engineering, University of Science - VNUHCM with GPA: 3.37/4.00",
    "💼 Currently working at Frontend Engineer Position (ReactJS, Angular, NextJS)",
    "📚🎓🧠 Actively expanding my skills in Backend development to become a full-stack software engineer, "
    "aiming to deliver complete, end-to-end solutions.",
]


def length(route):
    return sum(abs(x2 - x) + abs(y2 - y) for (x, y), (x2, y2) in zip(route, route[1:]))


def at(route, distance):
    for (x, y), (x2, y2) in zip(route, route[1:]):
        step = abs(x2 - x) + abs(y2 - y)
        if distance <= step:
            return x + (x2 - x) * distance / step, y + (y2 - y) * distance / step
        distance -= step
    raise ValueError("beyond the end of the route")


def path(route):
    return "M" + "L".join(f"{x:g} {y:g}" for x, y in route)


def snake(front, back, trunk, rest):
    """Six blocks looping over a route. The back three take their own way after `trunk` px."""
    total = length(front)
    assert abs(total - length(back)) < 1e-6, "both halves must be equally long to meet again"
    seconds = total / SPEED
    moving = still = ""
    for i in reversed(range(6)):  # head last, so it is painted on top
        half = i // 3
        timing = f'dur="{seconds:.3f}s" begin="{i * BRICK / SPEED - seconds:.3f}s" repeatCount="indefinite"'
        motion = f'<animateMotion {timing} calcMode="linear" path="{path((front, back)[half])}"'
        brick, eyes = f'<use href="#b{half}"/>', ""
        if i == 0 or (i == 3 and trunk < total):  # the back half has a face only while on its own
            blink = half and (f'<animate attributeName="opacity" {timing} calcMode="discrete" '
                              f'values="0;1" keyTimes="0;{trunk / total:.4f}"/>') or ""
            eyes = f'<g>{motion} rotate="auto"/><g><use href="#e"/>{blink}</g></g>'
        moving += f"<g>{brick}{motion}/></g>{eyes}"
        x, y = at(front, rest - i * BRICK)
        face = "" if i else '<use href="#e"/>'
        still += f'<g transform="translate({x:g} {y:g})">{brick}{face}</g>'
    return f'<g class="moving">{moving}</g><g class="still">{still}</g>'


def document(width, height, content):
    r = BRICK / 2
    bricks = "".join(
        f'<g id="b{n}"><rect x="{-r}" y="{-r}" width="{BRICK}" height="{BRICK}" rx="2.7" fill="{dark}"/>'
        f'<rect x="{-r}" y="{-r}" width="{BRICK}" height="{BRICK - 1.7}" rx="2.7" fill="{base}"/>'
        f'<circle cy=".3" r="3.7" fill="{dark}"/><circle cy="-.8" r="3.7" fill="{light}"/></g>'
        for n, (base, light, dark) in enumerate((CORAL, TEAL)))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<style>.still{{display:none}}@media (prefers-reduced-motion:reduce){{.moving{{display:none}}.still{{display:inline}}}}</style>
<defs>
{bricks}
<g id="e"><path d="M1.3-3.6h0M1.3 3.6h0" stroke="#fff" stroke-width="5.3" stroke-linecap="round"/><path d="M2.4-3.6h0M2.4 3.6h0" stroke="#231f20" stroke-width="2.7" stroke-linecap="round"/></g>
</defs>
{content}
</svg>
"""


def border(d):
    return f'<path d="{d}" fill="none" stroke="#8b949e" stroke-opacity=".5"/>'


def rule(width, leftwards):
    y = EDGE
    # runs on past the edge until the tail is out, then starts over on the other side
    route = [(-BRICK, y), (width + 6 * BRICK, y)]
    if leftwards:
        route = [(width - x, y) for x, y in route]
    return document(width, 2 * EDGE, border(f"M0 {y}H{width}") +
                    snake(route, route, length(route), width * .4))


def frame(cell_w, cell_h, cells, stacked):
    """Two equal cells. The snake follows the divider, splits at its end and joins at its start."""
    w, h = (cell_w, 2 * cell_h) if stacked else (2 * cell_w, cell_h)
    if stacked:
        trunk, half = [(0, cell_h), (w, cell_h)], [(w, 0), (0, 0), (0, cell_h)]
        other = [(x, h - y) for x, y in half]
    else:
        trunk, half = [(cell_w, h), (cell_w, 0)], [(0, 0), (0, h), (cell_w, h)]
        other = [(w - x, y) for x, y in half]
    inside = "".join(f'<g transform="translate({0 if stacked else n * cell_w} {n * cell_h if stacked else 0})">{c}</g>'
                     for n, c in enumerate(cells))
    lines = border(f"M0 0H{w}V{h}H0z{path(trunk)}")
    return document(w + 2 * EDGE, h + 2 * EDGE, f'<g transform="translate({EDGE} {EDGE})">{inside}{lines}'
                    f'{snake(trunk + half, trunk + other, length(trunk), length(trunk) * .7)}</g>')


def picture(name, kind, x, y, width, height, scale=1):
    data = base64.b64encode((SVG / name).read_bytes()).decode()
    return (f'<image transform="translate({x:g} {y:g}) scale({scale:g})" width="{width}" height="{height}" '
            f'href="data:image/{kind};base64,{data}"/>')


def chart(name, cell_w, top=None, cell_h=None):
    """A metrics chart fitted to the cell's width, at `top` or centred. Returns (svg, height)."""
    name = f"metrics.plugin.{name}.svg"
    size = re.search(r'<svg[^>]* width="(\d+)" height="(\d+)"', (SVG / name).read_text(encoding="utf-8"))
    width, height = map(int, size.groups())
    scale = min(1, (cell_w - 24) / width)
    y = (cell_h - height * scale) / 2 if top is None else top
    return picture(name, "svg+xml", (cell_w - width * scale) / 2, y, width, height, scale), height * scale


def about(cell_w, stacked, color):
    text_h = 236 if stacked else 222
    reactions, reactions_h = chart("reactions", cell_w, text_h)
    cell_h = round(max(text_h + reactions_h + 12, 312))
    lines = "".join(f'<p style="margin:0 0 16px">{p}</p>' for p in ABOUT)
    text = (f'<foreignObject x="14" y="14" width="{cell_w - 28}" height="{text_h - 14}"><div xmlns="http://www.w3.org/1999/xhtml" '
            f'style="font:14px/1.5 -apple-system,BlinkMacSystemFont,\'Segoe UI\',\'Noto Sans\',Helvetica,Arial,sans-serif;color:{color}">'
            f'{lines}</div></foreignObject>')
    cat = picture("../banner.gif", "gif", (cell_w - 280) / 2, (cell_h - 280) / 2, 280, 280)
    return frame(cell_w, cell_h, [text + reactions, cat], stacked)


def charts(cell_w, stacked):
    names = "isocalendar", "wakatime"
    cell_h = round(max(chart(n, cell_w, 0)[1] for n in names) + 32)
    return frame(cell_w, cell_h, [chart(n, cell_w, cell_h=cell_h)[0] for n in names], stacked)


if __name__ == "__main__":
    for suffix, width in ("", 846), ("-mobile", 360):
        stacked = bool(suffix)
        cell = width - 2 * EDGE if stacked else width // 2 - EDGE
        files = {
            "right": rule(width, False),
            "left": rule(width, True),
            "about-light": about(cell, stacked, "#1f2328"),
            "about-dark": about(cell, stacked, "#f0f6fc"),
            "charts": charts(cell, stacked),
        }
        for name, content in files.items():
            (SVG / f"snake-{name}{suffix}.svg").write_text(content, encoding="utf-8", newline="\n")
