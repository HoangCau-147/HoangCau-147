"""Draws the profile as one bordered block with a snake crawling on its borders. Run: python svg/snake.py

GitHub allows nothing on top of a README, so text, charts and snake share one image. The text is
read from profile.html, between <!-- name --> and <!-- /name -->: edit it there.
The metrics workflow runs this on every push and daily, so the image follows the text and charts,
and the snake gets a new random journey each time (an SVG in a README cannot roll dice itself).
"""
import base64
import heapq
import json
import random
import re
from dataclasses import dataclass, field
from math import ceil, cos, hypot, pi, sin
from pathlib import Path

SVG = Path(__file__).parent
BLOCK, PITCH, SPEED = 12, 15, 140  # square size, distance between squares, px/s
LENGTH, LONGEST = 4, 12  # squares; a snake that grew past LONGEST starts over at LENGTH
ROUNDS = 2  # how often one snake spreads over the whole block before the animation repeats
CROWD = 3  # from this many snakes on, those leaving a portal rather join another one
MOUTH, SPIT = (145, 195), 5  # where the cat roars in its picture; snakes it spits out at once
WAVES = [("#ff9a00", 7), ("#55d2b9", 5), ("#ffd23f", 5), ("#e1141a", 4), ("#ff9a00", 5), ("#55d2b9", 4), ("#ffd23f", 4), ("#ff9a00", 3)]  # colour, width
CALM = 5.5  # seconds between two roars, about
SHADES = [(154, 11, 16), (225, 20, 26), (240, 138, 128), (248, 204, 197)]  # head to tail
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
CSS = (
    "h3{font-size:19px;margin:0 0 12px;color:var(--accent)}h4{font-size:15px;margin:0 0 10px}p,ul,blockquote{margin:0 0 12px}"
    "ul{padding-left:18px}li{margin-bottom:5px}blockquote{border-left:3px solid #00be9e;padding-left:10px;color:var(--dim)}"
    "kbd{font:12px/1 " + FONT + ";display:inline-block;padding:4px 7px;margin:2px 0;border-radius:5px;background:#00be9e1f}"
    "kbd svg{width:13px;height:13px;margin-right:5px;vertical-align:-2px}.t>div>:last-child,ul>:last-child{margin-bottom:0}"
)


# --- content -------------------------------------------------------------------------------

def section(name):
    profile = (SVG / "profile.html").read_text(encoding="utf-8")
    found = re.search(rf"<!-- {name} -->(.*?)<!-- /{name} -->", profile, re.S)
    assert found, f"profile.html has lost its <!-- {name} --> section"
    icons = json.loads((SVG / "icons.json").read_text(encoding="utf-8"))

    def with_logo(match):
        if match[1] not in icons:
            return match[0]
        color, shape = icons[match[1]]
        return f'<kbd><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="{color}" d="{shape}"/></svg>{match[1]}</kbd>'
    return re.sub(r"<kbd>(.*?)</kbd>", with_logo, found[1].strip().replace("&nbsp;", "&#160;"))


def text_width(words, size):
    """Roughly what the common sans-serif fonts need, a little on the wide side."""
    return size * 1.05 * sum(.28 if c in " .,:;'|!()-/ijltfr" else .85 if c in "mwMW" else .66 if c.isupper()
                             else 1.3 if ord(c) > 0x2000 else .54 for c in words)


def text_height(html, width):
    """Room the text needs, from wrapping it word by word."""
    total = 0
    for tag, body in re.findall(r"<(h3|h4|p|li|blockquote)[^>]*>(.*?)</\1>", html, re.S):
        size, margin = {"h3": (19, 12), "h4": (15, 10), "li": (14, 5)}.get(tag, (14, 12))
        room = width - {"li": 18, "blockquote": 13}.get(tag, 0)
        lines, x = 1, 0
        body = re.sub(r"</?b>|&#160;", "", body).replace("&amp;", "&")
        for logo, skill, word in re.findall(r"<kbd>(<svg.*?</svg>)?(.*?)</kbd>|([^\s<]+)", body, re.S):
            w = text_width(word, size) if word else text_width(skill, 12) + 14 + 18 * bool(logo)
            if x and x + w > room:
                lines, x = lines + 1, 0
            x += w + size * .28
        total += lines * (26 if "<kbd>" in body else size * 1.5) + margin
    return total


def text(*names, align="left"):
    html = "".join(section(n) for n in names)

    def draw(w, h):
        return (f'<foreignObject x="14" y="0" width="{w - 28}" height="{h}"><div xmlns="http://www.w3.org/1999/xhtml" '
                f'class="t" style="height:{h}px;text-align:{align}"><div>{html}</div></div></foreignObject>')
    return lambda w: text_height(html, w - 28) + 26, draw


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
    # the analysis always hits its time limit, visitors need not know
    svg, warned = re.subn(r'<div class="row footnote warning">.*?</div>\s*</div>', "", svg, flags=re.S)
    svg = svg.replace(f'height="{height}"', f'height="{height - 22 * warned}"', 1)
    height -= 22 * warned
    svg = svg.replace("#0366d6", "#008f76").replace("#58a6ff", "#00be9e")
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


def number(value, label):
    def draw(w, h):
        size = min(34, w / 4.2)
        return (f'<text x="{w / 2:g}" y="{h / 2 + 4:g}" text-anchor="middle" font-family="{FONT}" fill="var(--accent)" '
                f'font-size="{size:g}" font-weight="700">{value}</text><text x="{w / 2:g}" y="{h / 2 + 26:g}" text-anchor="middle" '
                f'font-family="{FONT}" fill="var(--dim)" font-size="{min(14, w / 9):g}">{label}</text>')
    return lambda w: 100, draw


def numbers():
    """What the language analysis found. It stops at a time limit, so these are at least-values."""
    svg = (SVG / "metrics.plugin.languages.indepth.svg").read_text(encoding="utf-8")
    lines = sum(float(n) * {"": 1, "k": 1e3, "m": 1e6}[unit] for n, unit in re.findall(r"([\d.]+)([km]?) lines", svg))
    files, languages = re.search(r"in (\d+) edited files", svg)[1], re.search(r"(\d+) Languages", svg)[1]
    return [number(f"{lines / 1000:.0f}k+", "lines of code"), number(f"{files}+", "files edited"), number(languages, "languages")]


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


def distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def between(a, b, part):
    return round(a[0] + (b[0] - a[0]) * part), round(a[1] + (b[1] - a[1]) * part)


def on_piece(spot, piece):
    return distance(piece[0], spot) + distance(spot, piece[1]) == distance(*piece)


@dataclass(eq=False)
class Snake:
    drawn: int  # squares of its own
    start: float
    origin: tuple
    end: float
    to: tuple
    size: int = 0  # squares including those that joined behind
    behind: list = field(default_factory=list)  # (snake, squares in front of it)

    def cut(self, end, to):
        self.end, self.to = end, to
        for snake, ahead in self.behind:
            snake.end, snake.to = end + ahead * PITCH / SPEED, to


def spread(pieces, landings, size):
    """Snakes land at the given (seconds, piece) and split at every corner, one of LENGTH into each direction.

    Nobody gets lost: who enters a portal leaves another one at once, equally long, on a border
    nobody has been to or right behind another snake, which it joins. Snakes that run into each
    other join too. It ends when all borders are done and a single snake is left, in a portal.
    Returns (snakes, those that landed, portals, end, size of the last snake).
    """
    ways = {}
    for a, b in pieces:
        ways.setdefault(a, []).append(b)
        ways.setdefault(b, []).append(a)
    fresh = {frozenset(p) for p in pieces}
    reached, on, snakes, landed, portals, events = set(), {}, [], [], [], []
    alive = []  # those leading the way; the ones behind them are part of them

    def crawl(size, start, a, b, event=None):
        snake = Snake(size, start, a, start + distance(a, b) / SPEED, b, size)
        snakes.append(snake)
        if event:
            alive.append(snake)
            heapq.heappush(events, (snake.end, len(snakes), event, snake, None))
        return snake

    def leave(size, now, piece=None):
        """Out of a portal somewhere else, or on the given piece."""
        room = [s for s in alive if s.size <= LONGEST and s.end - now > .15
                and (now - s.start) * SPEED - s.size * PITCH > 5]
        if room and not piece and not (fresh and len(alive) < CROWD):
            leader = min(room, key=lambda s: (s.size + size > LONGEST, random.random()))
            passed = ((now - leader.start) * SPEED - leader.size * PITCH) / distance(leader.origin, leader.to)
            spot = between(leader.origin, leader.to, passed)
            leader.behind.append((crawl(size, now, spot, leader.to), leader.size))
            leader.size += size
        else:
            choice = fresh or {frozenset(p) for p in pieces}
            piece = list(piece or random.choice(sorted(sorted(p) for p in choice if distance(*p) > 200) or sorted(map(sorted, choice))))
            random.shuffle(piece)
            spot = between(*piece, random.uniform(.15, .35))
            ends = [p for p in piece if p not in reached]
            if frozenset(piece) in fresh and ends:
                on[frozenset(piece)] = crawl(size, now, spot, random.choice(ends), "corner")
            else:
                crawl(size, now, spot, between(spot, piece[1], random.uniform(.7, .9)), "portal")
            fresh.discard(frozenset(piece))
        portals.append((now, spot, size))

    for n, (time, piece) in enumerate(landings):  # only the first snake has been around before
        heapq.heappush(events, (time, n - len(landings), "landing", LENGTH if n else size, piece))
    while True:
        now, _, event, snake, other = heapq.heappop(events)
        if event == "landing":
            leave(snake, now, other)
            landed.append(snakes[-1])
            portals.pop()
            continue
        if snake.end != now:  # was cut short by a meeting
            continue
        here = snake.to
        alive = [s for s in alive if s not in (snake, other)]
        if event == "corner" and here not in reached:
            reached.add(here)
            for there in ways[here]:
                piece = frozenset((here, there))
                other = on.get(piece)
                if piece in fresh:
                    fresh.discard(piece)
                    on[piece] = crawl(LENGTH, now, here, there, "corner")
                elif other and other.to == here and other.end > now:  # someone is coming: meet halfway
                    gap = (other.end - now) / 2
                    spot = between(here, other.origin, gap * SPEED / distance(here, other.origin))
                    other.cut(now + gap, spot)
                    mine = crawl(LENGTH, now, here, spot)
                    alive.append(mine)
                    mine.end = now + gap
                    heapq.heappush(events, (mine.end, len(snakes), "meeting", mine, other))
                else:
                    crawl(LENGTH, now, here, between(here, there, random.uniform(.5, .8)), "portal")
        else:
            size = snake.size + (other.size if other else 0)
            portals.append((now, here, size))
            size = size if size <= LONGEST else LENGTH
            if not fresh and not alive and not any(e[2] == "landing" for e in events):
                return snakes, landed, portals, now, size
            leave(size, now)


def animate(kind, frames, loop, mode="linear"):
    """`frames` are (seconds, value); before the first and after the last one the value is zero."""
    rest = "0" if kind in ("stroke-opacity", "r") else "0 0"
    frames = [(0, rest), (frames[0][0], rest), *frames, (frames[-1][0], rest), (loop, rest)]
    assert all(a[0] <= b[0] for a, b in zip(frames, frames[1:])), "time runs forward"
    tag = f'animate attributeName="{kind}"' if rest == "0" else f'animateTransform attributeName="transform" type="{kind}"'
    return (f'<{tag} dur="{loop:.2f}s" repeatCount="indefinite" calcMode="{mode}" '
            f'values="{";".join(v for _, v in frames)}" keyTimes="{";".join(f"{s / loop:.6g}" for s, _ in frames)}"/>')


def snake(pieces, mouth):
    """Returns (drawing, seconds at which the cat spits snakes out, length of the animation)."""
    snakes, portals, spits, flights, end, size = [], [], [], {}, .8, LENGTH
    for n in range(ROUNDS):
        while True:
            # one after the other out of the mouth, to anywhere; the further, the longer it takes
            launches = [(end + n * .1, piece) for n, piece in enumerate(random.sample(pieces, SPIT))]
            more, landed, doors, ended, left = spread(
                pieces, [(at + .5 + distance(mouth, between(*piece, .5)) / 900, piece) for at, piece in launches], size)
            # the last snake is spat out as one of the very first again; now and then two miss each other for ages
            if ended - end < 25 and (n < ROUNDS - 1 or left == LENGTH):
                break
        for one in landed:
            at = next(at for at, piece in launches if on_piece(one.origin, piece))
            (x, y), (to_x, to_y), rise = mouth, one.origin, 90 if one.origin[1] > mouth[1] else 30
            flights[one] = [(at + (one.start - at) * u, (round(x + (to_x - x) * u), round(y + (to_y - y) * u - rise * 4 * u * (1 - u))))
                            for u in (i / 10 for i in range(10))]
        spits.append(end)
        snakes, portals, end, size = snakes + more, portals + doors, ended, left
    loop = max(at + size * PITCH / SPEED for at, _, size in portals) + .5
    squares = []
    for snake in snakes:
        path = [*flights.get(snake, []), (snake.start, snake.origin), (snake.end, snake.to)]
        for i in range(snake.drawn):
            shade = i * 3 / (snake.drawn - 1)
            low, high = SHADES[int(shade)], SHADES[min(3, int(shade) + 1)]
            color = "#" + "".join(f"{round(x + (y - x) * (shade % 1)):02x}" for x, y in zip(low, high))
            frames = [(s + i * PITCH / SPEED, f"{x + 99} {y}") for s, (x, y) in path]
            squares.append((i, f'<use href="#q" x="-99" fill="{color}">{animate("translate", frames, loop)}</use>'))
    doors = "".join(
        f'<g transform="translate({x} {y})"><g transform="scale(0)"><use href="#p"/>'
        f'{animate("scale", [(s - .6, "0 0"), (s - .2, "1 1"), (s + size * PITCH / SPEED, "1 1"), (s + size * PITCH / SPEED + .3, "0 0")], loop)}</g></g>'
        for s, (x, y), size in portals)
    # heads last, so they are painted on top
    return doors + "".join(square for _, square in sorted(squares, key=lambda q: -q[0])), spits, loop


# --- cat -----------------------------------------------------------------------------------

# cat.webp holds banner.gif as a grid of 6 columns: the calm frame, then the 27 moving ones. As a gif
# it would have its own clock, and drift away from the snake and the sound waves.
CAT = (lambda w: 328, lambda w, h: f'<g class="still" transform="translate({(w - 300) / 2:g} {(h - 300) / 2:g})"><use href="#cat"/></g>')


def roars(spits, loop):
    """A roar with every spit, and evenly spread ones in between."""
    times = []
    for a, b in zip(spits, [*spits[1:], spits[0] + loop]):
        n = max(1, round((b - a) / CALM))
        times += [a + (b - a) * i / n for i in range(n)]
    return times


def cat(times, loop, left, top, w, h):
    """Drawn from the corner of the picture; the waves run over the whole block, given as a rectangle."""
    reach = max(hypot(x - MOUTH[0], y - MOUTH[1]) for x in (left, left + w) for y in (top, top + h))

    def act(kind, steps, mode="linear"):
        return animate(kind, [(t + s, v) for t in times for s, v in steps], loop, mode)

    # the mouth is open widest .77 s after the first moving frame
    film = [(i * .07 - .77, f"{(i + 1) % 6 * -300} {(i + 1) // 6 * -300}") for i in range(27)] + [(27 * .07 - .77, "0 0")]
    shake = [(i * .05 - .1, f"{x} {y}") for i, (x, y) in enumerate(
        [(0, 0), (-4, 2), (5, -3), (-5, -2), (4, 3), (-4, 2), (4, -2), (-3, -2), (3, 2), (-2, 1), (2, -1), (0, 0)])]
    waves = "".join(  # faint once they run over text; plain opacity makes Safari a third slower
        f'<circle fill="none" stroke="{color}" stroke-width="{width}" stroke-opacity="0">{act("r", [(s, "15"), (s + 2.8, f"{reach:.0f}")])}'
        f'{act("stroke-opacity", [(s, "0"), (s + .08, "1"), (s + .4, ".9"), (s + .8, ".45"), (s + 2.4, ".35"), (s + 2.8, "0")])}</circle>'
        for n, (color, width) in enumerate(WAVES) for s in [n * .1 - .1])
    points = " ".join(f"{(98 if i % 2 else 76) * dx:.0f},{(46 if i % 2 else 31) * dy:.0f}" for i in range(28)
                      for dx, dy in [(cos(i * pi / 14), sin(i * pi / 14))])
    word = (f'<g transform="translate(214 62) rotate(9)"><g transform="scale(0)">'
            f'{act("scale", [(0, "0 0"), (.12, "1.25 1.25"), (.22, ".95 .95"), (.3, "1.05 1.05"), (.85, "1 1"), (1, "0 0")])}'
            f'<polygon points="{points}" fill="#ffd23f" stroke="#231f20" stroke-width="3" stroke-linejoin="round"/>'
            f'<text y="9" text-anchor="middle" textLength="124" lengthAdjust="spacingAndGlyphs" font-family="{FONT}" font-size="27" '
            f'font-weight="900" font-style="italic" fill="#e1141a">GRAAAW!</text></g></g>')
    return (f'<g>{act("translate", shake)}<g clip-path="url(#frame)"><g>{act("translate", film, "discrete")}<use href="#cats"/></g></g></g>'
            f'<clipPath id="block"><rect x="{left:g}" y="{top:g}" width="{w:g}" height="{h:g}"/></clipPath>'
            f'<g clip-path="url(#block)"><g transform="translate({MOUTH[0]} {MOUTH[1]})">{waves}</g></g>{word}')


def page(rows, width):
    edge = width // 60  # room for the snake to stick out; the banner in README.md has the same margin
    w = width - 2 * edge
    inside, sizes, y = "", [], 0
    for cells in rows:
        cell_w = w / len(cells)
        h = ceil(max(measure(cell_w) for measure, _ in cells))
        for n, (_, draw) in enumerate(cells):
            if cells[n] is CAT:
                corner = n * cell_w + (cell_w - 300) / 2, y + (h - 300) / 2
            inside += f'<g transform="translate({n * cell_w:g} {y})">{draw(cell_w, h)}</g>'
        sizes.append((h, len(cells)))
        y += h
    pieces = borders(sizes, w)
    journey, spits, loop = snake(pieces, (corner[0] + MOUTH[0], corner[1] + MOUTH[1]))
    frames = base64.b64encode((SVG / "cat.webp").read_bytes()).decode()
    lines = "".join("M%g %gL%g %g" % (*a, *b) for a, b in pieces)
    still = "".join(f'<use href="#q" x="{60 - i * PITCH}" fill="rgb{SHADES[i]}"/>' for i in range(4))
    r = BLOCK / 2
    # carry the borders of the four contact cells above down to the block
    joints = "".join(f"M{x} 0V{-edge}" for x in (0, *(width * n // 4 - edge for n in (1, 2, 3)), w))
    # ink and paper switch together, so the text stays readable even if the page around has the other theme
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{y + 2 * edge}" viewBox="0 0 {width} {y + 2 * edge}" preserveAspectRatio="none">
<style>svg{{--ink:#1f2328;--dim:#59636e;--accent:#007f69;--paper:#fff}}@media (prefers-color-scheme:dark){{svg{{--ink:#f0f6fc;--dim:#9198a1;--accent:#55d2b9;--paper:#0d1117}}}}
.paper{{fill:var(--paper)}}.t{{color:var(--ink);font:14px/1.5 {FONT};display:flex;flex-direction:column;justify-content:center;padding:14px 0;box-sizing:border-box}}{CSS}
.still{{display:none}}@media (prefers-reduced-motion:reduce){{.moving{{display:none}}.still{{display:inline}}}}</style>
<defs><rect id="q" x="{-r}" y="{-r}" width="{BLOCK}" height="{BLOCK}" rx="2.5"/>
<g id="p"><circle r="7" fill="#231f20" stroke="#00846c" stroke-width="2"/><circle r="3.5" fill="none" stroke="#55d2b9" stroke-width="1.5"/></g>
<image id="cats" width="1800" height="1500" href="data:image/webp;base64,{frames}"/><clipPath id="frame"><rect width="300" height="300"/></clipPath>
<g id="cat" clip-path="url(#frame)"><use href="#cats"/></g></defs>
<g transform="translate({edge} {edge})"><rect class="paper" width="{w}" height="{y}"/>{inside}<path d="{joints}{lines}" fill="none" stroke="#8b949e" stroke-opacity=".5"/>
<g class="moving"><g transform="translate({corner[0]:g} {corner[1]:g})">{cat(roars(spits, loop), loop, -corner[0], -corner[1], w, y)}</g>{journey}</g><g class="still">{still}</g></g>
</svg>
"""


if __name__ == "__main__":
    stats = numbers()
    desktop = [
        [text("intro")],
        [below(text("about"), chart("reactions")), CAT],
        [text("experience")],
        stats,
        [chart("languages.indepth")],
        [text("projects", "store")],
        [text("health")],
        [text("finshark")],
        [text("closing", align="right")],
    ]
    mobile = [r for row in desktop for r in ([row] if row is stats else [[cell] for cell in row])]
    for name, layout, width in ("snake", desktop, 840), ("snake-mobile", mobile, 360):
        (SVG / f"{name}.svg").write_text(page(layout, width), encoding="utf-8", newline="\n")
