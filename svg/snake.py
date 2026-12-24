"""Draws the profile as one bordered block with a snake crawling on its borders. Run: python svg/snake.py

GitHub allows nothing on top of a README, so text, charts and snake share one image. The text is
read from the "Text version" of README.md, between <!-- name --> and <!-- /name -->: edit it there.
The metrics workflow runs this on every push and daily, so the image follows the text and charts,
and the snake gets a new random journey each time (an SVG in a README cannot roll dice itself).
"""
import base64
import random
import re
from math import ceil
from pathlib import Path

SVG = Path(__file__).parent
EDGE = 8  # room around the block for the snake to stick out
BLOCK, PITCH, SPEED = 12, 15, 170  # square size, distance between squares, px/s
LENGTH, LONGEST = 4, 12  # squares; a snake that grew past LONGEST starts over at LENGTH
JOURNEY = 90  # seconds before the journey repeats
SHADES = [(154, 11, 16), (225, 20, 26), (240, 138, 128), (248, 204, 197)]  # head to tail
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
CSS = (
    "h3{font-size:19px;margin:0 0 12px}h4{font-size:15px;margin:0 0 10px}p,ul,blockquote{margin:0 0 12px}"
    "ul{padding-left:18px}li{margin-bottom:5px}blockquote{border-left:3px solid #8b949e80;padding-left:10px;color:var(--dim)}"
    "kbd{font:12px/1 " + FONT + ";display:inline-block;padding:4px 7px;margin:2px 0;border-radius:5px;background:#8b949e30}"
)


# --- content -------------------------------------------------------------------------------

def section(name):
    readme = (SVG.parent / "README.md").read_text(encoding="utf-8")
    found = re.search(rf"<!-- {name} -->(.*?)<!-- /{name} -->", readme, re.S)
    assert found, f"README.md has lost its <!-- {name} --> section"
    return found[1].strip().replace("&nbsp;", "&#160;")


def text_height(html, width):
    """Room the text needs. Generous, because every visitor's fonts differ a little."""
    total = 0
    for tag, body in re.findall(r"<(h3|h4|p|li|blockquote)[^>]*>(.*?)</\1>", html, re.S):
        size, margin = {"h3": (19, 12), "h4": (15, 10), "li": (14, 5)}.get(tag, (14, 12))
        chars = len(re.sub(r"<[^>]+>|&#160;", "", re.sub(r"\s+", " ", body))) + 1.2 * body.count("<kbd>")
        room = width - (18 if tag == "li" else 0)
        total += ceil(chars * size * .56 / room) * (27 if "<kbd>" in body else size * 1.5) + margin
    return total


def text(*names, valign="start"):
    html = "".join(section(n) for n in names)

    def draw(w, h):
        return (f'<foreignObject x="14" y="0" width="{w - 28}" height="{h}"><div xmlns="http://www.w3.org/1999/xhtml" '
                f'class="t" style="height:{h}px;justify-content:{valign}"><div>{html}</div></div></foreignObject>')
    return lambda w: text_height(html, w - 28) + 34, draw


def image(content, kind, width, height):
    data = base64.b64encode(content).decode()

    def scale(w):
        return min(1, (w - 24) / width)

    def draw(w, h):
        k = scale(w)
        return (f'<image transform="translate({(w - width * k) / 2:g} {(h - height * k) / 2:g}) scale({k:g})" '
                f'width="{width}" height="{height}" href="data:image/{kind};base64,{data}"/>')
    return lambda w: height * scale(w) + 28, draw


def chart(name):
    svg = (SVG / f"metrics.plugin.{name}.svg").read_text(encoding="utf-8")
    width, height = map(int, re.search(r'<svg[^>]* width="(\d+)" height="(\d+)"', svg).groups())
    return image(without_filters(svg).encode(), "svg+xml", width, height)


def without_filters(svg):
    """Paint the calendar's shaded sides directly: its 372 filters slow Firefox down to 8 fps."""
    slopes = dict(re.findall(r'<filter id="(\w+)">.*?slope="([\d.]+)"', svg, re.S))

    def shaded(match):
        def channel(value):  # SVG filters work on linear light, not on sRGB values
            c = int(value, 16) / 255
            c = (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4) * float(slopes[match[2]])
            return round(255 * (c * 12.92 if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055))
        return 'fill="#' + "".join(f"{channel(match[1][n:n + 2]):02x}" for n in (0, 2, 4)) + '"'
    return re.sub(r'fill="#([0-9a-f]{6})" filter="url\(#(\w+)\)"', shaded, svg)


def below(top, bottom):
    def draw(w, h):
        split = h - bottom[0](w)
        return top[1](w, split) + f'<g transform="translate(0 {split:g})">{bottom[1](w, h - split)}</g>'
    return lambda w: top[0](w) + bottom[0](w), draw


# --- borders and snake ---------------------------------------------------------------------

def borders(rows, width):
    """Every piece of border between two corners, as (start, end), rightwards or downwards."""
    columns, sides, y = {0: {0, width}}, [], 0
    for height, count in rows:
        inner = [round(width * n / count) for n in range(count + 1)]
        columns[y] = columns.get(y, set()) | set(inner)
        columns[y + height] = set(inner)
        sides += [((x, y), (x, y + height)) for x in inner]
        y += height
    return sides + [((a, y), (b, y)) for y, xs in columns.items() for a, b in zip(sorted(xs), sorted(xs)[1:])]


def direction(a, b):
    return (b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1])


def distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def journey(pieces):
    """A random walk as (snakes, portals): it turns, teleports, and splits around a rectangle.

    Both ways around a rectangle are equally long, so the halves always meet at the far corner.
    Snakes are (squares, [(time, point), ...] of the head); portals are (from, till, point).
    """
    ways = {}
    for a, b in pieces:
        ways.setdefault(a, []).append(b)
        ways.setdefault(b, []).append(a)

    def bordered(a, b):
        while a != b:
            a = next((n for n in ways[a] if direction(a, n) == direction(a, b)), None)
            if a is None:
                return False
        return True

    loops = {}
    for a in ways:
        for c in ways:
            b, d = (c[0], a[1]), (a[0], c[1])
            if a[0] != c[0] and a[1] != c[1] and b in ways and d in ways and distance(a, c) < 1500 \
                    and bordered(a, b) and bordered(b, c) and bordered(a, d) and bordered(d, c):
                loops.setdefault(a, []).append((b, d, c))

    def somewhere():
        a, b = random.choice([p for p in pieces if distance(*p) > 120])
        k = random.uniform(.3, .7)
        return (a, b), (round(a[0] + (b[0] - a[0]) * k), round(a[1] + (b[1] - a[1]) * k))

    snakes, portals = [], []
    piece, spot = somewhere()
    time, size = .8, LENGTH
    portals.append((time, spot))
    here = random.choice(piece)
    head = [(time, spot), (time + distance(spot, here) / SPEED, here)]
    came = {direction(here, spot)}  # never turn back into the own body
    while True:
        time = head[-1][0]
        ahead = [n for n in ways[here] if direction(here, n) not in came]
        around = [(b, d, c) for b, d, c in loops.get(here, ())
                  if not {direction(here, b), direction(here, d)} & came
                  and {direction(c, n) for n in ways[c]} - {direction(c, b), direction(c, d)}]
        action = random.random()
        if around and action < .45 and time < JOURNEY:
            b, d, c = random.choice(around)
            snakes.append((size, head))
            for corner in b, d:
                half = time + distance(here, corner) / SPEED
                snakes.append((max(LENGTH, size // 2), [(time, here), (half, corner), (half + distance(corner, c) / SPEED, c)]))
            size = size + LENGTH if size < LONGEST else LENGTH
            head, came, here = [(time + distance(here, c) / SPEED, c)], {direction(c, b), direction(c, d)}, c
        elif action > .65 or time >= JOURNEY:
            after = random.choice(ahead)
            k = random.uniform(.3, .7)
            door = (round(here[0] + (after[0] - here[0]) * k), round(here[1] + (after[1] - here[1]) * k))
            time += distance(here, door) / SPEED
            head.append((time, door))
            portals.append((time, door))
            if time >= JOURNEY:  # the way out of this last portal is the first one of the next round
                snakes.append((size, head))
                return snakes, portals, time + LONGEST * PITCH / SPEED + .5
            piece, spot = somewhere()
            while abs(spot[1] - door[1]) < 200:
                piece, spot = somewhere()
            portals.append((time, spot))
            here = random.choice(piece)
            head += [(time, spot), (time + distance(spot, here) / SPEED, here)]
            came = {direction(here, spot)}
        else:
            after = random.choice(ahead)
            head.append((time + distance(here, after) / SPEED, after))
            came, here = {direction(after, here)}, after


def animate(kind, frames, loop):
    """`frames` are (seconds, value); before the first and after the last one the value is `0 0`."""
    frames = [(0, "0 0"), (frames[0][0], "0 0"), *frames, (frames[-1][0], "0 0"), (loop, "0 0")]
    assert all(a[0] <= b[0] for a, b in zip(frames, frames[1:])), "time runs forward"
    return (f'<animateTransform attributeName="transform" type="{kind}" dur="{loop:.2f}s" repeatCount="indefinite" '
            f'values="{";".join(v for _, v in frames)}" keyTimes="{";".join(f"{s / loop:.6g}" for s, _ in frames)}"/>')


def snake(pieces):
    snakes, portals, loop = journey(pieces)
    squares = []
    for size, head in snakes:
        for i in range(size):
            shade = i * 3 / (size - 1)
            low, high = SHADES[int(shade)], SHADES[min(3, int(shade) + 1)]
            color = "#" + "".join(f"{round(x + (y - x) * (shade % 1)):02x}" for x, y in zip(low, high))
            frames = [(s + i * PITCH / SPEED, f"{x + 99} {y}") for s, (x, y) in head]
            squares.append((i, f'<use href="#q" x="-99" fill="{color}">{animate("translate", frames, loop)}</use>'))
    stay = LONGEST * PITCH / SPEED + .3
    doors = "".join(
        f'<g transform="translate({x} {y})"><g transform="scale(0)"><use href="#p"/>'
        f'{animate("scale", [(s - .6, "0 0"), (s - .2, "1 1"), (s + stay - .3, "1 1"), (s + stay, "0 0")], loop)}</g></g>'
        for s, (x, y) in portals)
    # heads last, so they are painted on top
    return doors + "".join(square for _, square in sorted(squares, key=lambda q: -q[0]))


def page(rows, width):
    w = width - 2 * EDGE
    inside, sizes, y = "", [], 0
    for cells in rows:
        cell_w = w / len(cells)
        h = ceil(max(measure(cell_w) for measure, _ in cells))
        for n, (_, draw) in enumerate(cells):
            inside += f'<g transform="translate({n * cell_w:g} {y})">{draw(cell_w, h)}</g>'
        sizes.append((h, len(cells)))
        y += h
    pieces = borders(sizes, w)
    lines = "".join("M%g %gL%g %g" % (*a, *b) for a, b in pieces)
    still = "".join(f'<use href="#q" x="{60 - i * PITCH}" fill="rgb{SHADES[i]}"/>' for i in range(4))
    r = BLOCK / 2
    # carry the borders of the four contact cells above down to the block
    joints = "".join(f"M{x} 0V{-EDGE}" for x in (0, *(width * n // 4 - EDGE for n in (1, 2, 3)), w))
    # ink and paper switch together, so the text stays readable even if the page around has the other theme
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{y + 2 * EDGE}" viewBox="0 0 {width} {y + 2 * EDGE}" preserveAspectRatio="none">
<style>svg{{--ink:#1f2328;--dim:#59636e;--paper:#fff}}@media (prefers-color-scheme:dark){{svg{{--ink:#f0f6fc;--dim:#9198a1;--paper:#0d1117}}}}
.paper{{fill:var(--paper)}}.t{{color:var(--ink);font:14px/1.5 {FONT};display:flex;flex-direction:column;padding:14px 0;box-sizing:border-box}}{CSS}
.still{{display:none}}@media (prefers-reduced-motion:reduce){{.moving{{display:none}}.still{{display:inline}}}}</style>
<defs><rect id="q" x="{-r}" y="{-r}" width="{BLOCK}" height="{BLOCK}" rx="2.5"/>
<g id="p"><circle r="7" fill="#231f20" stroke="#7460f0" stroke-width="2"/><circle r="3.5" fill="none" stroke="#55d2b9" stroke-width="1.5"/></g></defs>
<g transform="translate({EDGE} {EDGE})"><rect class="paper" width="{w}" height="{y}"/>{inside}<path d="{joints}{lines}" fill="none" stroke="#8b949e" stroke-opacity=".5"/>
<g class="moving">{snake(pieces)}</g><g class="still">{still}</g></g>
</svg>
"""


if __name__ == "__main__":
    cat = image((SVG.parent / "banner.gif").read_bytes(), "gif", 300, 300)
    desktop = [
        [text("intro")],
        [below(text("about"), chart("reactions")), cat],
        [text("experience")],
        [chart("isocalendar"), chart("wakatime")],
        [text("projects", valign="center")],
        [text("store"), text("health"), text("finshark")],
        [chart("languages.indepth"), text("closing", valign="center")],
    ]
    mobile = [[cell] for row in desktop for cell in row]
    for name, layout, width in ("snake", desktop, 848), ("snake-mobile", mobile, 360):
        (SVG / f"{name}.svg").write_text(page(layout, width), encoding="utf-8", newline="\n")
