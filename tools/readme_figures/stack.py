"""A square kilometer with its 100 cells in isometric view, once per part of the method, in the state that the part leaves behind.

Light carries the square from one state to the next. Cells and heights are invented. The numbers around the second grid are
those of the cell in the figure ``regression``.
"""
from __future__ import annotations

import math

from tools.readme_figures import svgkit as kit
from tools.readme_figures.svgkit import lock, loop, num, path, point, text

WHITE, SPARK = "#dfe6f7", "#d9d3ff"
SHADES = {"b": kit.PUBLISHED, "o": kit.RESTORED, "v": kit.VIOLET, "w": WHITE}
COLORS = (kit.PUBLISHED, kit.VIOLET, kit.RESTORED, kit.PINK, kit.GREEN)  # of the parts
PUBLISHED, DENOISED, FILLED, FITTED, FINAL = range(5)
# One row per line, from the back to the left front; the height of a cell, 0 = nobody lives there
HEIGHTS = ("0122310101",
           "1346421020",
           "2478631200",
           "1597520001",
           "2665300021",
           "1342000312",
           "2120003210",
           "1100070120",
           "0010021201",
           "1001102010")
# h = household count hidden, n = count shifted by the census noise, H = home, . = published
KINDS = (".h..n.h..h",
         "h.n..n..h.",
         ".n..n.hh..",
         "h.n..h...h",
         ".n..n...nh",
         "h..n...nh.",
         ".hh...n.h.",
         "nh...H.hn.",
         "..h..hnh.h",
         "h..hh.h.h.")
CELLS = sorted(((i, j) for j in range(10) for i in range(10) if HEIGHTS[j][i] != "0"), key=lambda cell: (sum(cell), cell))
TRADE = ((1, 4), (4, 1))  # two cells that trade households in the last part
SECONDS = 26.0
ARRIVAL = (3.4, 7.8, 12.4, 17.0, 21.2)  # seconds at which the light reaches the grid of a part
DONE, AGAIN = 84, 90  # percent of the loop until which a change holds, and at which the state before is back


def late(seconds: float) -> str:
    """A change starts when the light arrives."""
    return f' style="animation-delay:{num(seconds, 2)}s"'


def shade(color: str, part: float) -> str:
    """The color mixed with the background."""
    channels = [(int(color[i:i + 2], 16), int(kit.BACKGROUND[i:i + 2], 16)) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(a * part + b * (1 - part)):02x}" for a, b in channels)


def states(i: int, j: int) -> list[tuple[tuple[str, int], ...]]:
    """What stands on a cell after each part: colors and heights from the ground up, nothing for a gap."""
    height, kind = int(HEIGHTS[j][i]), KINDS[j][i]
    if kind == "h":
        return [(), (), *[(("o", height),)] * 3]
    if kind == "H":
        return [(("b", height),)] * 2 + [(("w", height),)] * 3
    own, true = ("v", height + (-1 if (i + j) % 2 and height > 2 else 1)) if kind == "n" else ("b", height)
    estimate = 1 if (i + 2 * j) % 3 == 0 else 0  # what the fit adds
    shift = (1 if i > j else -1) if estimate and (i + j) % 3 else 0  # in the last part, inside a column of the same height
    return [(("b", height),), *[((own, true),)] * 2] + [
        tuple(part for part in ((own, true + estimate - orange), ("o", orange)) if part[1]) for orange in (estimate, estimate + shift)]


class Grid:
    """``a`` is half the width of a cell."""

    def __init__(self, a: float):
        self.a, self.half, self.unit, self.scale, self.symbols = a, 10 * a, .38 * a, a / 19.8, {}

    def at(self, i: int, j: int, x: float, y: float) -> tuple[float, float]:
        return x + (i - j) * self.a, y + (i + j - 9) * self.a / 2

    def top(self, i: int, j: int, state: int, x: float, y: float) -> tuple[float, float]:
        """The top of a column on the grid around x, y."""
        return self.at(i, j, x, y - self.unit * sum(height for _, height in states(i, j)[state]))

    @staticmethod
    def diamond(x: float, y: float, a: float) -> str:
        return f"M{num(x - a)} {num(y)}l{num(a)} {num(-a / 2)}l{num(a)} {num(a / 2)}l{num(-a)} {num(a / 2)}z"

    def _symbol(self, name: str, drawing: str) -> str:
        self.symbols.setdefault(name, f'<g id="{name}">{drawing}</g>')
        return f'<use href="#{name}"'

    def column(self, color: str, height: int) -> str:
        """The start of a tag that shows the column, without its place."""
        a, b, h, fill = self.a * .86, self.a * .43, height * self.unit, SHADES[color]
        return self._symbol(f"{color}{height}", (
            f'<path fill="{shade(fill, .62)}" d="M{num(-a)} 0v{num(-h)}l{num(a)} {num(b)}v{num(h)}z"/>'
            f'<path fill="{shade(fill, .4)}" d="M0 {num(b)}v{num(-h)}l{num(a)} {num(-b)}v{num(h)}z"/>'
            f'<path fill="{fill}" d="{self.diamond(0, -h, a)}"/>'))

    def gap(self) -> str:
        return self._symbol("gap", f'<path fill="{kit.BACKGROUND}" stroke="{kit.MUTED}" stroke-width="{num(1.7 * self.scale)}" stroke-dasharray="3 3"'
                                   f' d="{self.diamond(0, 0, self.a * .8)}"/>')

    def stand(self, segments, x: float, y: float) -> str:
        """Segments on top of each other."""
        out = ""
        for color, height in segments:
            out += f'{self.column(color, height)} x="{num(x)}" y="{num(y)}"/>'
            y -= height * self.unit
        return out

    def plate(self, x: float, y: float, color: str) -> str:
        a, edge = self.half, num(.35 * self.a)
        lines = "".join(f"M{num(x - a + k * self.a)} {num(y - k * self.a / 2)}l{num(a)} {num(a / 2)}"
                        f"M{num(x - a + k * self.a)} {num(y + k * self.a / 2)}l{num(a)} {num(-a / 2)}" for k in range(1, 10))
        return (f'<path fill="{shade(color, .34)}" d="M{num(x - a)} {num(y)}v{edge}l{num(a)} {num(a / 2)}v-{edge}z"/>'
                f'<path fill="{shade(color, .2)}" d="M{num(x)} {num(y + a / 2)}v{edge}l{num(a)} {num(-a / 2)}v-{edge}z"/>'
                f'<path fill="#121c3c" stroke="{color}" stroke-opacity=".6" stroke-width="2" d="{self.diamond(x, y, a)}"/>'
                f'<path fill="none" stroke="#22305c" stroke-width="1" d="{lines}"/>')

    def scene(self, k: int, x: float, y: float) -> str:
        """The square as part ``k`` leaves it, with the change from the state before."""
        return self.plate(x, y, COLORS[k]) + self.cells(k, x, y, ARRIVAL[k])

    def cells(self, k: int, x: float, y: float, second: float, wave: float = .05) -> str:
        """The columns of part ``k``. They change from ``second`` on, row after row from the back to the front."""
        out = ""
        for i, j in CELLS:
            (u, v), stages, kind, start = self.at(i, j, x, y), states(i, j), KINDS[j][i], late(second + (i + j) * wave)
            before, after, here = stages[k - 1] if k else (), stages[k], f'<g transform="translate({num(u)} {num(v)})">'
            shaky = f'{here}{self.column(*stages[0][0])} class="shake"{late(-((i * 7 + j * 3) % 17) / 10)}/></g>' if kind == "n" else ""
            if kind == "h" and k <= FILLED:
                out += f'{self.gap()} x="{num(u)}" y="{num(v)}"/>'
                out += f'{here}{self.column(*after[0])} class="grow"{start}/></g>' if k == FILLED else ""
            elif k == PUBLISHED and shaky:
                out += shaky
            elif k == PUBLISHED or before == after:
                out += self.stand(after, u, v)
            elif k == FITTED:  # the missing part comes from the sums above
                cap = self.stand(after[1:], u, v - after[0][1] * self.unit)
                out += f'{self.stand(before, u, v)}<g class="drop"{start}>{cap}</g>'
            else:
                old = shaky if k == DENOISED and shaky else self.stand(before, u, v)
                out += f'<g class="old motion"{start}>{old}</g><g class="new"{start}>{self.stand(after, u, v)}</g>'
        return out

    def trade(self, x: float, y: float) -> str:
        """Two locked columns and the exchange between them."""
        s, ((u0, v0), (u1, v1)) = self.scale, (self.top(i, j, FINAL, x, y) for i, j in TRADE)
        out = lock(num(u0), num(v0 - 10), kit.GREEN) + lock(num(u1), num(v1 - 10), kit.GREEN)
        for (a, b), (c, d), lift in (((u0 - 3, v0 - 32), (u1 + 3, v1 - 34), 74 * s), ((u1 - 9, v1 - 30), (u0 + 9, v0 - 28), 32 * s)):
            mid, top = (a + c) / 2, min(b, d) - lift
            curve, angle = f"M{num(a)} {num(b)}Q{num(mid)} {num(top)} {num(c)} {num(d)}", math.atan2(d - top, c - mid)
            head = "M" + "L".join(f"{num(c + r * math.cos(angle + turn))} {num(d + r * math.sin(angle + turn))}"
                                  for r, turn in ((10, 2.6), (0, 0), (10, -2.6)))
            out += path(curve, kit.GREEN, 2.8) + path(head, kit.GREEN, 2.8) + path(curve, "#fff", 3.6, 'pathLength="100" class="trade motion"')
        return out

    def regression(self, x: float, y: float, deviations: list[float], second: float = ARRIVAL[DENOISED]) -> tuple[str, str]:
        """The census numbers of a cell around the grid, and the light that runs from them to one point and on to the noisy cells."""
        s, wide, top = self.scale, self.half + 14 * self.scale, y - 128 * self.scale
        bars, threads, beams = {True: "", False: ""}, "", ""
        for n, deviation in enumerate(deviations):
            angle = 2 * math.pi * (n + .5) / len(deviations)
            c, d, long = math.cos(angle), math.sin(angle) / 2, s * (4 + 7 * min(abs(deviation), 2.2))
            start = f"M{num(x + wide * c)} {num(y + wide * d)}"
            bars[abs(deviation) > .8] += f"{start}l{num(long * c)} {num(long * d)}"
            if n % 3 == 0:
                threads += f"{start}Q{num(x + wide * c * .72)} {num(top + 26 * s + wide * d * .4)} {num(x)} {num(top)}"
        for i, j in CELLS:
            if KINDS[j][i] == "n":
                u, v = self.top(i, j, DENOISED, x, y)
                beams += f"M{num(x)} {num(top)}L{num(u)} {num(v)}"
        return ("".join(path(d, kit.PUBLISHED, num(3 * s), f'stroke-opacity="{.95 if strong else .5}"') for strong, d in bars.items()),
                path(threads, kit.VIOLET, 1.3, 'stroke-opacity=".38"') + path(threads, SPARK, 2, f'class="flow motion"{late(second)}')
                + path(beams, kit.VIOLET, 1.6, 'stroke-opacity=".6"') + path(beams, SPARK, 3, f'class="flow motion"{late(second + .5)}')
                + point(x, top, num(24 * s), kit.VIOLET, 'fill-opacity=".3"') + point(x, top, 9, kit.VIOLET) + point(x, top, 4, "#fff"))

    def sums(self, x: float, y: float, down: float, words: list[str]) -> str:
        """The numbers of the square above the cells, with thin lines that fall ``down`` to the grid."""
        color, a, size = kit.PINK, self.half, 23
        lines = "".join(f"M{num(x + s * a)} {num(y + t * a / 2)}v{num(down)}" for s, t in ((-.5, .5), (0, 1), (.5, .5)))
        return (f'<path fill="none" stroke="{color}" stroke-opacity=".4" stroke-width="1.6" stroke-dasharray="2 5" d="{lines}"/>'
                f'<path fill="{color}" fill-opacity=".13" stroke="{color}" stroke-opacity=".9" stroke-width="2" d="{self.diamond(x, y, a)}"/>'
                + kit.lines(words, x, y + 8 - (len(words) - 1) * size * .55, size, kit.TEXT, 500, "middle", 1.1))

    def lengths(self, x: float, y: float, coarse: tuple[float, float]) -> str:
        """Names of the three squares: 10 km, 1 km and 100 m."""
        a, s, (v, small) = self.half, self.scale, coarse
        beside = x - 10 * small > 90  # room for the name on the left, otherwise it stands above
        return ((text("10 km", x - 10 * small - 12, v + 8, 22, kit.MUTED, anchor="end") if beside
                 else text("10 km", x, v - 5 * small - 12, 22, kit.MUTED, anchor="middle"))
                + path(f"M{num(x - a + 5 * s)} {num(y + 22 * s)}L{num(x - 6 * s)} {num(y + a / 2 + 16.5 * s)}", kit.MUTED, 1.6, 'stroke-opacity=".7"')
                + text("1 km", x - a * .5 - 10 * s, y + a * .25 + 27 * s + 18, 22, kit.MUTED, anchor="end")
                + path(f"M{num(x + 4 * s)} {num(y + a / 2 + 17.5 * s)}l{num(self.a)} {num(-self.a / 2)}", kit.TEXT, 3)
                + text("100 m", x + 24 * s + 6, y + a / 2 + 16 * s + 16, 22, kit.TEXT))


def coarse_square(x: float, y: float, a: float) -> str:
    """The square of 10 km, every square of 1 km with a number."""
    grid, levels = Grid(a), {}
    for j in range(10):
        for i in range(10):
            levels.setdefault((i * 7 + j * 11 + i * j) % 4, []).append(grid.diamond(*grid.at(i, j, x, y), a * .88))
    return grid.plate(x, y, kit.PUBLISHED) + "".join(
        f'<path fill="{shade(kit.PUBLISHED, (.35, .5, .68, .9)[level])}" d="{"".join(tiles)}"/>' for level, tiles in sorted(levels.items()))


def _shaft(x: float, gates: list[tuple[float, float, float, float]]) -> tuple[str, str]:
    """Falling light from one grid to the next: half width and height of both ends."""
    defs, body = "", ""
    for k, (color, (r0, y0, r1, y1)) in enumerate(zip(COLORS, gates)):
        defs += (f'<linearGradient id="l{k}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{color}" stop-opacity=".02"/>'
                 f'<stop offset="1" stop-color="{color}" stop-opacity=".2"/></linearGradient>')
        body += (f'<path fill="url(#l{k})" d="M{num(x - r0)} {num(y0)}L{num(x - r1)} {num(y1)}L{num(x)} {num(y1 + r1 / 2)}'
                 f'L{num(x + r1)} {num(y1)}L{num(x + r0)} {num(y0)}L{num(x)} {num(y0 + r0 / 2)}z"/>')
        body += "".join(f'<path class="fall" fill="none" stroke="{color}" stroke-opacity=".75" stroke-width="2.4" stroke-linecap="round"'
                        f' d="M{num(x + s * r0)} {num(y0)}L{num(x + s * r1)} {num(y1)}"/>' for s in (-1, 1))
    return defs, body


def stack(a: float, x: float, coarse: tuple[float, float], centers: list[float], deviations: list[float], words: list[str]) -> tuple[str, str, str]:
    """CSS, definitions and drawing of all grids around ``x``. ``coarse`` is the place and the size of the square of 10 km."""
    grid, (high, small) = Grid(a), coarse
    chosen = high + 3 * small  # the square of 1 km that the light takes along
    defs, shaft = _shaft(x, [(small, chosen, grid.half, centers[0])] + [(grid.half, y0, grid.half, y1) for y0, y1 in zip(centers, centers[1:])])
    numbers, threads = grid.regression(x, centers[DENOISED], deviations)
    above = 206 * grid.scale
    before = {DENOISED: numbers, FITTED: grid.sums(x, centers[FITTED] - above, above, words)}
    behind = {PUBLISHED: grid.lengths(x, centers[PUBLISHED], coarse), DENOISED: threads, FINAL: grid.trade(x, centers[FINAL])}
    body = shaft + coarse_square(x, high, small) + (f'<path fill="#fff" fill-opacity=".3" stroke="#fff" stroke-width="2.6" stroke-linejoin="round"'
                                              f' d="{grid.diamond(x, chosen, small)}"/>')
    body += "".join(before.get(k, "") + grid.scene(k, x, y) + behind.get(k, "") for k, y in enumerate(centers))
    shape = grid.diamond(0, 0, grid.half)
    body += (f'<g class="plane motion"><path fill="#fff" fill-opacity=".1" stroke="#fff" stroke-width="2.5" vector-effect="non-scaling-stroke" d="{shape}"/>'
             f'<path fill="none" stroke="#fff" stroke-opacity=".22" stroke-width="12" vector-effect="non-scaling-stroke" d="{shape}"/></g>')
    return _motion(grid.scale) + _plane(x, [(chosen, .1 * small / a), *((y - 6, 1) for y in centers)]), defs + "".join(grid.symbols.values()), body


def _motion(scale: float) -> str:
    """CSS of the changes. Each one holds for most of the loop."""
    whole = f"{num(SECONDS)}s"

    def up(distance: float) -> str:
        return f"transform:translateY({num(-distance * scale)}px)"

    css = loop("grow", f"0%{{transform:scaleY(0)}}3%{{transform:scaleY(1.12)}}5%,{DONE}%{{transform:none}}{AGAIN}%,100%{{transform:scaleY(0)}}", f"{whole} ease-out")
    css += loop("new", f"0%{{opacity:0}}3%,{DONE}%{{opacity:1}}{AGAIN}%,100%{{opacity:0}}", f"{whole} linear")
    css += loop("old", f"0%{{opacity:1}}3%,{DONE}%{{opacity:0}}{AGAIN}%,100%{{opacity:1}}", f"{whole} linear")
    css += loop("drop", f"0%{{{up(70)};opacity:0}}1%{{opacity:1}}4%{{transform:none}}5.5%{{{up(9)}}}7%{{transform:none}}8%{{{up(3)}}}"
                        f"9%,{DONE}%{{transform:none;opacity:1}}{AGAIN}%,100%{{transform:none;opacity:0}}", f"{whole} ease-in-out")
    css += loop("shake", "0%,100%{transform:scaleY(.8)}50%{transform:scaleY(1.2)}", "1.7s ease-in-out")
    css += loop("flow", "0%{stroke-dashoffset:0;opacity:0}1%,13%{opacity:1}16%,100%{stroke-dashoffset:-900;opacity:0}", f"{whole} linear",
                "stroke-dasharray:8 16;")
    css += loop("trade", "0%{stroke-dashoffset:100;opacity:0}8%{opacity:1}55%{stroke-dashoffset:0;opacity:1}80%,100%{stroke-dashoffset:-100;opacity:0}",
                "3s ease-in-out", "stroke-dasharray:100 100;")
    return css + loop("fall", "to{stroke-dashoffset:-44}", "1.5s linear", "stroke-dasharray:3 19;")


def _plane(x: float, stops: list[tuple[float, float]]) -> str:
    """CSS of the plane of light. ``stops`` are its height and size on the square of 10 km and on every grid."""
    steps, place = "", ""
    for k, ((y, size), second) in enumerate(zip(stops, (0, *ARRIVAL))):
        place = f"transform:translate({num(x)}px,{num(y)}px) scale({num(size, 3)})"
        steps += f"{num(second / SECONDS * 100)}%{{opacity:{1 if k else 0};{place}}}{num((second + .6) / SECONDS * 100)}%{{opacity:1;{place}}}"
    return loop("plane", f"{steps}92%,100%{{opacity:0;{place}}}", f"{num(SECONDS)}s ease-in-out")
