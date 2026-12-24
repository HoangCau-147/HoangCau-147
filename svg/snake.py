"""Generates snake-1..4.svg, the lego snake dividers of the README. Run: python svg/snake.py

The snake leaves a strip through a portal and comes out of the next one. Strips 1 and 3
split it in two, strips 2 and 4 join it again. Points are (column, row) on the grid.
shortcut: strips only stay in step if they load together, GitHub cannot sync images.
"""
from pathlib import Path

CELL, COLS, ROWS, PAD = 22, 45, 5, 12
SPEED = 8  # cells per second
LEG = 8  # seconds from one strip to the next
LOOP = 2 * LEG  # two snakes travel half the page apart, so strips 1/3 and 2/4 run together
CORAL, TEAL = ("#f8654a", "#ff967f", "#b83c25"), ("#00be9e", "#55d2b9", "#007f69")


def flip(points):
    return [(c, 4 - r) for c, r in points]


def split(trunk, branch):
    return trunk + branch, trunk + flip(branch)


def join(branch, trunk):
    return branch + trunk, flip(branch) + trunk


# (front half's route, back half's route, fork point, does it split there?)
STRIPS = [
    (*split([(0, 2), (14, 2)], [(14, 0), (24, 0), (24, 1), (32, 1), (32, 0), (44, 0)]), (14, 2), True),
    (*join([(0, 0), (10, 0), (10, 1), (18, 1), (18, 0), (30, 0)], [(30, 2), (44, 2)]), (30, 2), False),
    (*split([(0, 2), (6, 2), (6, 0), (12, 0), (12, 4), (18, 4), (18, 2), (25, 2)], [(25, 0), (44, 0)]), (25, 2), True),
    (*join([(0, 0), (18, 0)], [(18, 2), (25, 2), (25, 4), (31, 4), (31, 0), (37, 0), (37, 2), (44, 2)]), (18, 2), False),
]


def cells(route):
    out = [route[0]]
    for (c, r), (c2, r2) in zip(route, route[1:]):
        assert c == c2 or r == r2, "routes only turn at right angles"
        for _ in range(abs(c2 - c) + abs(r2 - r)):
            c, r = c + (c2 > c) - (c2 < c), r + (r2 > r) - (r2 < r)
            out.append((c, r))
    return out


def xy(cell):
    return cell[0] * CELL + CELL // 2, cell[1] * CELL + CELL // 2 + PAD


def strip(index):
    *routes, fork, splits = STRIPS[index]
    walks = [cells(r) for r in routes]
    length = len(walks[0]) - 1
    assert length == len(walks[1]) - 1, "halves must stay three cells apart"
    phase = index % 2 * LEG
    assert (length + 5) / SPEED <= LEG, "snake must be gone before the next strip starts"
    fork_at = walks[0].index(fork)
    left, right = xy((1, 0))[0], xy((COLS - 2, 0))[0]

    def key(seconds):
        return f"{(phase + seconds) / LOOP:.4f}"

    track = "".join(
        f'<use href="#t" x="{x}" y="{y}"/>'
        for cell in sorted({*walks[0], *walks[1]}) for x, y in [xy(cell)])
    portals = "".join(
        f'<use href="#p" x="{xy((c, r))[0]}" y="{xy((c, r))[1]}"/>'
        for c, end in ((1, 0), (COLS - 2, -1)) for r in sorted({w[end][1] for w in walks}))

    moving = still = ""
    for i in reversed(range(6)):  # head last, so it is painted on top
        half = i // 3
        body = f'<use href="#b{half}"/>'
        d = "M" + "L".join("%d %d" % xy(p) for p in routes[half])
        start, end = i / SPEED, (i + length) / SPEED

        def motion(extra=""):
            return (f'<animateMotion dur="{LOOP}s" repeatCount="indefinite" calcMode="linear" path="{d}" '
                    f'keyPoints="0;0;1;1" keyTimes="0;{key(start)};{key(end)};1"{extra}/>')

        eyes = eyes_still = ""
        if i % 3 == 0:
            blink = ""
            if half:  # the back half only has a face while it is on its own
                shown = "0;1" if splits else "1;0"
                blink = (f'<animate attributeName="opacity" dur="{LOOP}s" repeatCount="indefinite" calcMode="discrete" '
                         f'values="{shown}" keyTimes="0;{key((i + fork_at) / SPEED)}"/>')
            eyes = f'<g>{motion(" rotate=\"auto\"")}<g><use href="#e"/>{blink}</g></g>'
            eyes_still = '<use href="#e"/>'
        moving += f"<g>{body}{motion()}</g>{eyes}"
        x, y = xy(walks[half][(fork_at + 9 if splits else fork_at - 3) - i])
        still += f'<g transform="translate({x} {y})">{body}{eyes_still}</g>'

    bricks = "".join(
        f'<g id="b{n}"><rect x="-10.5" y="-10.5" width="21" height="21" rx="4" fill="{dark}"/>'
        f'<rect x="-10.5" y="-10.5" width="21" height="18.5" rx="4" fill="{base}"/>'
        f'<circle cy=".4" r="5.6" fill="{dark}"/><circle cy="-1.2" r="5.6" fill="{light}"/></g>'
        for n, (base, light, dark) in enumerate((CORAL, TEAL)))
    width, height = COLS * CELL, ROWS * CELL + 2 * PAD
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">
<style>
.track{{opacity:.2}}.still{{display:none}}
.ring{{animation:spin 6s linear infinite}}
@keyframes spin{{to{{stroke-dashoffset:-44}}}}
@media (prefers-reduced-motion:reduce){{.moving{{display:none}}.still{{display:inline}}.ring{{animation:none}}}}
</style>
<defs>
<g id="t"><rect x="-9.5" y="-9.5" width="19" height="19" rx="4" fill="#8b949e"/><circle r="5" fill="#fff" stroke="#57606a"/></g>
<g id="p"><ellipse rx="10" ry="20" fill="#231f20" stroke="#00be9e" stroke-width="3"/><ellipse class="ring" rx="10" ry="20" fill="none" stroke="#ff967f" stroke-width="3" stroke-dasharray="11"/></g>
<g id="e"><path d="M2-5.5h0M2 5.5h0" stroke="#fff" stroke-width="8" stroke-linecap="round"/><path d="M3.6-5.5h0M3.6 5.5h0" stroke="#231f20" stroke-width="4" stroke-linecap="round"/></g>
{bricks}
<clipPath id="c"><path d="M{left} 0H{right}V{height}H{left}z"/></clipPath>
</defs>
<g class="track" clip-path="url(#c)">{track}</g>
{portals}
<g clip-path="url(#c)"><g class="moving">{moving}</g><g class="still">{still}</g></g>
</svg>
"""


if __name__ == "__main__":
    for n in range(len(STRIPS)):
        ends = [[r[end][1] for r in STRIPS[(n + k) % 4][:2]] for k, end in ((0, -1), (1, 0))]
        assert ends[0] == ends[1], "a portal must lead to a portal on the same row"
        Path(__file__).with_name(f"snake-{n + 1}.svg").write_text(strip(n), encoding="utf-8", newline="\n")
