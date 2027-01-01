"""The whole method as one journey: a square kilometer passes five steps up to CleanCensus 2022 and, if wanted, three more up to 2025.

A stage shows the square in the state of the step at hand, the panel says what happens, and a line with all stops keeps the overview.
Cells, houses and the numbers above them are invented. The large numbers come from the tables of the other figures and from the code.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from cleancensus.denoise import SIZE_CLASS_EDGES, TARGETS
from cleancensus.estimation import buildings
from cleancensus.estimation.ages import staying
from tools.readme_figures import svgkit as kit
from tools.readme_figures.method import INPUTS
from tools.readme_figures.stack import CELLS, FILLED, FINAL, FITTED, HEIGHTS, KINDS, SPARK, WHITE, Grid, coarse_square, late, shade, states
from tools.readme_figures.svgkit import box, lock, loop, num, path, point, text

TITLE = ("From the census to CleanCensus,", "and on to 2025")
NEW = ((5, 4), (6, 4), (5, 5), (6, 5), (4, 6), (5, 6))  # cells without homes in 2022, a new quarter in 2025
SHEDS = ((0, 3), (8, 2), (9, 4), (3, 6), (2, 7), (8, 8))  # cells with a garage and nobody in it
TREES = ((0, 0), (6, 0), (7, 1), (9, 1), (9, 2), (0, 8), (1, 8), (9, 7), (9, 9), (1, 9), (4, 8), (7, 9))
TOLD = ((2, 1, 24), (5, 2, 9), (1, 4, 17), (4, 4, 4), (8, 4, 2), (7, 6, 8), (3, 8, 3), (3, 6, 0), (8, 8, 0))  # cells and residents of a house there
NETWORK = (5, 7, 5, 1)  # nodes of each layer in the drawing
KNOWN = ("size", "floors", "kind", "address", "surroundings")  # what the network gets to know about a house
HIDDEN = ("households", "buildings", "owners", "vacant homes")
SCALES = ("10 km", "1 km", "100 m")
FIXED = ("residents", "households")  # what a cell keeps while it trades
COUNTED = ("residents", "ages", "homes")  # official counts of a municipality
# who moves: cell, side of the square, color, leaves (or arrives). Students share the blocks, families move into the new quarter.
STUDENT, FAMILY, NEWCOMER = kit.PINK, WHITE, kit.RESTORED
MOVES = (((2, 1), 0, STUDENT, True), ((2, 1), 1, STUDENT, False), ((1, 4), 0, STUDENT, True), ((1, 4), 0, STUDENT, False), ((5, 2), 1, FAMILY, True),
         ((5, 2), 1, FAMILY, False), ((5, 5), 1, NEWCOMER, False), ((6, 4), 1, NEWCOMER, False), ((4, 6), 0, NEWCOMER, False), ((7, 6), 1, FAMILY, True),
         ((3, 8), 0, FAMILY, False), ((5, 6), 0, NEWCOMER, False))
WALL, ROOF, LIT, GLOW, ROAD, TREE, SHED = "#c9d3ee", "#7f8fbd", "#ffe2b8", kit.RESTORED, "#1f2c5c", "#22654f", "#56658f"
DIM = "#3d4c80"  # what is still ahead
CENSUS = 5  # the stop that ends the census part


@dataclass(frozen=True)
class Stop:
    mark: str  # number of the step, empty at a finish
    label: str  # below the line
    title: str
    words: str
    number: str
    unit: str
    color: str
    seconds: float


def stops(release: dict, topics: dict, tables: list[dict], homes: dict) -> list[Stop]:
    """``tables`` are the national rows of residuals.csv, one for each table that is fitted on its own."""
    short, left = release["above_five"]
    missing = (topics["Wohnflaeche"]["10km"] - topics["Wohnflaeche"]["100m"]) / 1e6
    squares = {int(row["squares"]) for row in tables}
    if len(squares) != 1 or any(int(row["violations_after"]) for row in tables):
        raise ValueError("a square does not agree with its cells")
    with np.load(buildings.MODEL) as net:
        teachers = json.loads(str(net["about"]))["buildings"] / 1e6
    return [
        Stop("1", "Published tables", "Published tables", "The census leaves out small numbers and shifts many others, so its tables contradict each other.",
             f"{short:,}", "cells whose households need over five residents more than live there", kit.PUBLISHED, 5.2),
        Stop("2", "Correct noise", "Correct the noise", f"All tables of a cell describe the same people. Together, {INPUTS} numbers show which ones are off.",
             f"{len(TARGETS) * len(SIZE_CLASS_EDGES)}", "regressions, learned from the census itself", kit.VIOLET, 5.6),
        Stop("3", "Hidden numbers", "Estimate what is hidden", "What one table leaves out, another one shows.",
             f"{missing:.1f} million", "dwellings are missing in the cells of a single table", kit.RESTORED, 5.2),
        Stop("4", "Fit", "Fit from coarse to fine", "First 10 km, then 1 km, then 100 m. Cells and sums are scaled in turn until both agree.",
             f"{squares.pop():,}", f"squares agree with their cells in all {len(tables)} independent tables", kit.PINK, 5.6),
        Stop("5", "Fine-tune", "Fine-tune and check", "Cells trade household sizes until the households fit the people who live there.",
             f"{left:,}", f"contradictory cells are left. Before, it were {short:,}", kit.GREEN, 5.2),
        Stop("", "CleanCensus 2022", "CleanCensus 2022", "One grid for all of Germany whose tables fit together.",
             f"{release['cells']:,}", "cells of 100 m on census day", kit.GREEN, 4.2),
        Stop("6", "AI model", "An AI model reads the map", "A neural network has learned from the census how many people live in which house.",
             f"{teachers:.1f} million", "buildings in almost all of Germany were its teacher", kit.VIOLET, 7.2),
        Stop("7", "Time passes", "Time passes", "People grow older, move, and others take their place. New homes follow the official completions.",
             f"{100 * float(staying(3)[60]):.0f} %", "have stayed. Between 18 and 28, others have taken every place", kit.RESTORED, 7),
        Stop("8", "Official totals", "Meet the official totals", "Residents, ages and homes add up to the official count of every municipality.",
             f"{homes['municipalities']}", "municipalities of Greater Braunschweig, our example", kit.PINK, 5.2),
        Stop("", "End of 2025", "31 December 2025", "The same grid, three and a half years later.",
             f"{homes['residents']:,}", "residents in the example region", kit.GREEN, 4.6)]


@dataclass(frozen=True)
class Layout:
    """Places in the drawing area. ``sky`` is the middle of what hovers above the square."""

    height: float
    cell: float  # half the width of a cell
    x: float  # middle of the square
    y: float
    sky: float
    small: float  # type size in the sky
    network: tuple[float, ...]  # places of the layers
    node: float  # from one node to the next
    panel: tuple[float, float, float]  # first line and width of the text
    sizes: tuple[float, float, float, float]  # title, words, number, unit
    below: float  # from the title to the number
    line: tuple[float, float, float]  # first stop, last stop, height
    names: float  # type size of the names of the stops, 0 = only the two finishes


LAYOUTS = {kit.WIDE: Layout(822, 31.5, 404, 474, 176, 22, (232, 356, 480, 592), 29, (826, 190, 418), (35, 26, 76, 25), 300, (72, 1208, 726), 21),
           kit.PHONE: Layout(1300, 31, 360, 552, 250, 26, (202, 326, 450, 562), 31, (44, 806, 632), (43, 31, 80, 30), 262, (52, 668, 1212), 0)}


class Clock:
    """Turns seconds into percent of one loop and collects the CSS."""

    def __init__(self, stations: list[Stop]):
        self.start = [sum(s.seconds for s in stations[:k]) for k in range(len(stations) + 1)]
        self.whole, self.css = self.start[-1], ""

    def at(self, second: float) -> str:
        return num(100 * min(max(second, 0), self.whole) / self.whole, 2) + "%"

    def add(self, name: str, steps: list[tuple[float, str]], curve: str = "linear", extra: str = "") -> str:
        """A class from its states at given seconds. The first state also holds before, the last one after."""
        frames = f"0%{{{steps[0][1]}}}" + "".join(f"{self.at(second)}{{{state}}}" for second, state in steps) + f"100%{{{steps[-1][1]}}}"
        self.css += loop(name, frames, f"{num(self.whole, 2)}s {curve}", extra)
        return name

    def window(self, name: str, begin: float, finish: float, fade: float = .4) -> str:
        """A class that is visible from ``begin`` to ``finish`` only."""
        off, on = "opacity:0", "opacity:1"
        if begin <= 0:
            return self.add(name, [(0, on), (finish, on), (finish + fade, off), (self.whole - .35, off), (self.whole, on)])
        last = [(finish, on), (finish + fade, off)] if finish + fade < self.whole - .4 else [(self.whole - .8, on), (self.whole - .4, off)]
        return self.add(name, [(begin, off), (begin + fade, on), *last])

    def change(self, name: str, *steps: tuple[float, str], curve: str = "ease-out") -> None:
        """A change that starts with the delay of its element, holds for 20 seconds and returns when nobody sees it."""
        self.add(name, [*steps, (20, steps[-1][1]), (20.01, steps[0][1])], curve)


class Town:
    """Houses on the cells. ``a`` is half the width of a cell."""

    def __init__(self, a: float):
        self.a = a

    def spot(self, i: float, j: float, z: float = 0) -> tuple[float, float]:
        return (i - j) * self.a, (i + j) * self.a / 2 - z * self.a

    def face(self, fill: str, *corners: tuple[float, float, float]) -> str:
        return f'<path fill="{fill}" d="M' + "L".join(f"{num(u)} {num(v)}" for u, v in (self.spot(*corner) for corner in corners)) + 'z"/>'

    def house(self, i0: float, i1: float, j0: float, j1: float, high: float, roof: float, wall: str, top: str) -> str:
        """Two walls and a flat roof, or a gable roof along the longer side."""
        front, side = shade(wall, .7), shade(wall, .48)
        out = (self.face(front, (i0, j1, 0), (i1, j1, 0), (i1, j1, high), (i0, j1, high))
               + self.face(side, (i1, j0, 0), (i1, j1, 0), (i1, j1, high), (i1, j0, high)))
        if not roof:
            return out + self.face(top, (i0, j0, high), (i1, j0, high), (i1, j1, high), (i0, j1, high))
        peak, i, j = high + roof, (i0 + i1) / 2, (j0 + j1) / 2
        if i1 - i0 >= j1 - j0:
            return (out + self.face(shade(top, .6), (i0, j0, high), (i1, j0, high), (i1, j, peak), (i0, j, peak))
                    + self.face(side, (i1, j0, high), (i1, j1, high), (i1, j, peak))
                    + self.face(top, (i0, j1, high), (i1, j1, high), (i1, j, peak), (i0, j, peak)))
        return (out + self.face(top, (i0, j0, high), (i0, j1, high), (i, j1, peak), (i, j0, peak))
                + self.face(front, (i0, j1, high), (i1, j1, high), (i, j1, peak))
                + self.face(shade(top, .6), (i1, j0, high), (i1, j1, high), (i, j1, peak), (i, j0, peak)))

    def homes(self, size: int, wall: str, top: str) -> str:
        """The homes of a cell, from one small house to a block of flats."""
        small = {1: ((-.3, .26, -.24, .2),), 2: ((-.44, -.02, -.42, -.04), (.02, .44, .02, .42)), 3: ((-.46, .46, -.24, .2),),
                 4: ((-.46, .46, -.44, -.08), (-.46, .46, .08, .44))}
        if size in small:
            return "".join(self.house(*corners, .3, .24, wall, top) for corners in small[size])
        return self.house(-.42, .42, -.3, .3, .46 + .17 * (size - 4), 0, wall, top)

    def ground(self, x: float, y: float) -> str:
        """Roads and trees."""
        out = "".join(self.face(ROAD, (i0, j0, 0), (i1, j0, 0), (i1, j1, 0), (i0, j1, 0))
                      for i0, i1, j0, j1 in ((3.42, 3.58, -.5, 9.5), (-.5, 9.5, 6.42, 6.58), (7.42, 7.58, -.5, 6.5)))
        for i, j in TREES:
            for u, v in ((-.2, .1), (.2, -.12)):
                p, q = self.spot(i + u, j + v, .2)
                out += point(p, q, 6.5, TREE)
        return f'<g transform="translate({num(x)} {num(y - 4.5 * self.a)})">{out}</g>'


class Journey:
    def __init__(self, stations: list[Stop], place: Layout):
        self.stations, self.place, self.clock = stations, place, Clock(stations)
        self.grid, self.town = Grid(place.cell), Town(place.cell)
        self.start, self.x, self.y = self.clock.start, place.x, place.y
        a, at = place.cell, self.clock.change
        self.clock.css += loop("shake", "0%,100%{transform:scaleY(.78)}50%{transform:scaleY(1.22)}", "1.5s ease-in-out")
        at("grow", (0, "transform:scaleY(0)"), (.6, "transform:scaleY(1.12)"), (.9, "transform:none"))
        at("rise", (0, "transform:scale(0)"), (.45, "transform:scale(1.15)"), (.7, "transform:none"))
        at("sink", (0, "transform:none"), (.6, "transform:scaleY(0)"), curve="ease-in")
        at("new", (0, "opacity:0"), (.5, "opacity:1"))
        at("old", (0, "opacity:1"), (.5, "opacity:0"))
        # comes down together with the plane of ``sums``
        high = f"transform:translateY({num(-7 * a)}px)"
        at("drop", (0, f"{high};opacity:0"), (.05, f"{high};opacity:1"), (1.4, "transform:none;opacity:1"), (1.55, f"transform:translateY({num(-.25 * a)}px);opacity:1"),
           (1.7, "transform:none;opacity:1"), curve="ease-in-out")
        at("build", (0, f"transform:translateY({num(-3.4 * a)}px);opacity:0"), (.15, f"transform:translateY({num(-3.2 * a)}px);opacity:1"), (.8, "transform:none;opacity:1"), curve="ease-in")
        at("pop", (0, "transform:translateY(12px);opacity:0"), (.4, "transform:none;opacity:1"))
        at("flow", (0, "stroke-dashoffset:0;opacity:0"), (.4, "stroke-dashoffset:-40;opacity:1"), (3.6, "stroke-dashoffset:-760;opacity:1"), (4.2, "stroke-dashoffset:-900;opacity:0"), curve="linear")
        at("run", (0, "stroke-dashoffset:0;opacity:0"), (.1, "stroke-dashoffset:-50;opacity:1"), (.8, "stroke-dashoffset:-440;opacity:1"), (.9, "stroke-dashoffset:-500;opacity:0"), curve="linear")
        at("walk", (0, "stroke-dashoffset:0;opacity:0"), (.12, "stroke-dashoffset:-4;opacity:1"), (1.5, "stroke-dashoffset:-96;opacity:1"), (1.62, "stroke-dashoffset:-100;opacity:0"), curve="ease-in-out")
        here = f"transform:translate({num(self.x)}px,{num(self.y)}px)"
        at("wave", (0, f"{here} scale(1);opacity:0"), (.15, f"{here} scale(1.02);opacity:.8"), (1.7, f"{here} scale(1.3);opacity:0"))
        self.clock.css += (".flow{stroke-dasharray:8 16}.run{stroke-dasharray:0 2000}.walk{stroke-dasharray:0 300}"
                           ".wave{vector-effect:non-scaling-stroke}")

    def during(self, name: str, k: int, drawing: str, begin: float = 0, finish: float = 0, fade: float = .4, still: bool = False) -> str:
        """The drawing during stop ``k``, from ``begin`` seconds after its start to ``finish`` seconds after its end. ``still`` stays without motion."""
        self.clock.window(name, self.start[k] + begin, self.start[k + 1] + finish, fade)
        return f'<g class="{name}{"" if still else " motion"}">{drawing}</g>'

    def on(self, i: int, j: int, drawing: str) -> str:
        """The drawing with its origin on the ground of a cell."""
        u, v = self.grid.at(i, j, self.x, self.y)
        return f'<g transform="translate({num(u)} {num(v)})">{drawing}</g>'

    def above(self, i: int, j: int, lift: float = 16) -> tuple[float, float]:
        u, v = self.grid.at(i, j, self.x, self.y)
        return u, v - lift

    def symbol(self, name: str, drawing: str, motion: str, second: float) -> str:
        self.grid.symbols.setdefault(name, f'<g id="{name}">{drawing}</g>')
        return f'<use href="#{name}" class="{motion}"{late(second)}/>'

    def pill(self, words: str, x: float, y: float, color: str, second: float, locked: bool = False) -> tuple[str, float]:
        """A word in a frame that pops up, and its width."""
        size, room = self.place.small, 26 if locked else 0
        wide = kit.text_width(words, size, 500) + 32 + room
        sign = lock(num(x + 24), num(y - size * .28), color) if locked else ""
        return (f'<g class="pop"{late(second)}>' + box(x, y - size * 1.18, wide, size * 1.72, kit.PANEL, num(size * .86), f'stroke="{color}" stroke-width="2"')
                + sign + text(words, x + 16 + room, y, size, kit.TEXT, 500) + "</g>"), wide

    def pills(self, words: tuple[str, ...], y: float, color: str, second: float, locked: bool = False) -> tuple[str, list[float]]:
        """Centered pills in as many lines as needed, and the middle of each one."""
        gap, wide = 14, [self.pill(word, 0, 0, color, 0, locked)[1] for word in words]
        room, out, middles = 2 * self.grid.half + 10, "", []
        lines: list[list[int]] = [[]]
        for n, w in enumerate(wide):
            if lines[-1] and sum(wide[m] + gap for m in lines[-1]) + w > room:
                lines.append([])
            lines[-1].append(n)
        for row, members in enumerate(lines):
            at = self.x - (sum(wide[n] for n in members) + gap * (len(members) - 1)) / 2
            for n in members:
                out += self.pill(words[n], at, y + row * self.place.small * 2.1, color, second + .45 * n, locked)[0]
                middles.append((at + wide[n] / 2, y + row * self.place.small * 2.1 + self.place.small * .54))
                at += wide[n] + gap
        return out, middles

    # ---- the square -------------------------------------------------------------------------------------------------------------

    def edge(self) -> str:
        """The edge of the square in the color of the stop, and a ring that leaves the square when a stop begins."""
        shape, around, out = self.grid.diamond(self.x, self.y, self.grid.half), self.grid.diamond(0, 0, self.grid.half), ""
        for k, stop in enumerate(self.stations):
            out += self.during(f"e{k}", k, f'<path fill="none" stroke="{stop.color}" stroke-width="16" stroke-opacity=".13" stroke-linejoin="round" d="{shape}"/>'
                                           f'<path fill="none" stroke="{stop.color}" stroke-width="3" stroke-linejoin="round" d="{shape}"/>', still=k == CENSUS)
            for delay in (.1, .7) if not stop.mark else (.1,):
                out += f'<path class="wave motion" fill="none" stroke="{stop.color}" stroke-width="{3 if stop.mark else 5}" d="{around}"{late(self.start[k] + delay)}/>'
        return out

    def census_cells(self) -> str:
        """The columns of the census part, one state after the other at the same place. A state is hidden when the next one shows the same columns."""
        out = ""
        for k in range(CENSUS):
            change, wave = (1.5, 0) if k == FITTED else (1.1, .05)
            out += self.during(f"c{k}", k, self.grid.cells(k, self.x, self.y, self.start[k] + change, wave), 0,
                               self.stations[CENSUS].seconds + .02 if k == FINAL else .02, .02, k == FINAL)
        gone = "".join(self.on(i, j, f'<g class="sink"{late(self.start[6] + (i + j) * .03)}>{self.grid.stand(states(i, j)[FINAL], 0, 0)}</g>') for i, j in CELLS)
        return out + self.during("gone", 6, gone, 0, 1.4 - self.stations[6].seconds, .02)

    def ground(self) -> str:
        self.clock.window("ground", self.start[6] + .3, self.start[8] + 2.5)
        return f'<g class="ground motion">{self.town.ground(self.x, self.y)}</g>'

    def houses(self) -> str:
        """Houses, first as the map shows them, then lit by the residents that the network gives them, and the new quarter."""
        town, begin, out, lit = self.town, self.start[6], "", ""
        for j in range(10):
            for i in range(10):
                size, wait = int(HEIGHTS[j][i]), (i + j) * .05
                if size:
                    out += self.on(i, j, self.symbol(f"h{size}", town.homes(size, WALL, ROOF), "rise", begin + .7 + wait))
                    lit += self.on(i, j, self.symbol(f"k{size}", town.homes(size, LIT, GLOW), "new", begin + 4.1 + wait))
                elif (i, j) in SHEDS:
                    out += self.on(i, j, self.symbol("shed", town.house(-.24, .18, -.14, .14, .18, 0, SHED, SHED), "rise", begin + .7 + wait))
                elif (i, j) in NEW:
                    size = 1 + (i + 2 * j) % 4
                    lit += self.on(i, j, self.symbol(f"k{size}", town.homes(size, LIT, GLOW), "build", self.start[7] + 1.4 + .6 * NEW.index((i, j))))
        self.clock.window("homes", begin + .1, self.start[8] + 2.5)
        return f'<g class="homes motion">{out}{lit}</g>'

    def later_cells(self) -> str:
        """The columns at the end of 2025."""
        out = ""
        for j in range(10):
            for i in range(10):
                if (i, j) in NEW:
                    now = (("o", 1 + (i + j) % 3),)
                elif HEIGHTS[j][i] != "0":
                    now = states(i, j)[FINAL]
                    now = now if len(now) > 1 or (2 * i + j) % 5 else (*now, ("o", 1))
                else:
                    continue
                out += self.on(i, j, f'<g class="grow"{late(self.start[8] + 2.3 + (i + j) * .04)}>{self.grid.stand(now, 0, 0)}</g>')
        self.clock.window("after", self.start[8] + 2.2, self.start[10], .02)
        return f'<g class="after motion">{out}</g>'

    # ---- the sky ----------------------------------------------------------------------------------------------------------------

    def origin(self) -> str:
        """Where the square comes from: one of the 100 in a square of 10 km."""
        x, y, half, small = self.x, self.place.sky - 34, self.grid.half, 9.5
        chosen = y + 3 * small
        beam = (f'<path fill="url(#beam)" d="M{num(x - small)} {num(chosen)}L{num(x - half)} {num(self.y)}L{num(x)} {num(self.y - half / 2)}L{num(x + half)} {num(self.y)}'
                f'L{num(x + small)} {num(chosen)}z"/>')
        lines = "".join(path(f"M{num(x + s * small)} {num(chosen)}L{num(x + s * half)} {num(self.y)}", kit.PUBLISHED, 2.6, 'class="fall" stroke-opacity=".8"') for s in (-1, 1))
        mark = f'<path fill="#fff" fill-opacity=".35" stroke="#fff" stroke-width="2.6" d="{self.grid.diamond(x, chosen, small)}"/>'
        self.clock.css += loop("fall", "to{stroke-dashoffset:-44}", "1.5s linear", "stroke-dasharray:3 19;")
        return self.during("o", 0, beam + lines + coarse_square(x, y, small) + mark + self.grid.lengths(x, self.y, (y, small)), 0, -.2)

    def noise(self, deviations: list[float]) -> tuple[str, str]:
        """The numbers of a cell around the square, and the light that runs from them to the noisy cells."""
        ring, threads = self.grid.regression(self.x, self.y, deviations, self.start[1] + .5)
        return self.during("r", 1, ring, .1, -.2), self.during("t", 1, threads, .1, -.2)

    def hidden(self) -> str:
        """Names of what is estimated, and light that falls from them into the gaps."""
        begin, gaps = self.start[2], [cell for cell in CELLS if KINDS[cell[1]][cell[0]] == "h"]
        words, middles = self.pills(HIDDEN, self.place.sky - 46, kit.RESTORED, begin + .2)
        light = ""
        for n, (u, v) in enumerate(middles):
            d = "".join(f"M{num(u)} {num(v)}L{num(p)} {num(q)}" for p, q in (self.above(i, j, 6) for i, j in gaps[n::len(HIDDEN)]))
            light += (f'<g class="pop"{late(begin + .5 + .45 * n)}>{path(d, kit.RESTORED, 1.4, chr(39).join(("stroke-opacity=", ".3", "")))}</g>'
                      + path(d, "#fff", 6, f'class="run motion"{late(begin + .6 + .45 * n)}'))
        return self.during("w", 2, light + words, 0, -.3)

    def sums(self, name: str, k: int, words: tuple[str, ...], locked: bool) -> str:
        """A plane with the sums comes down on the cells and leaves what was missing."""
        a, begin, y = self.grid.a, self.start[k], self.y
        high, low = f"transform:translateY({num(-7 * a)}px)", "transform:none"
        self.clock.add(name, [(begin, f"{high};opacity:0"), (begin + .6, f"{high};opacity:1"), (begin + 1.5, f"{high};opacity:1"), (begin + 2.9, f"{low};opacity:1"),
                              (begin + 3.5, f"{low};opacity:0")], "ease-in-out")
        return (f'<g class="{name} motion"><path fill="{kit.PINK}" fill-opacity=".2" stroke="{kit.PINK}" stroke-width="2.6" stroke-linejoin="round" d="{self.grid.diamond(self.x, y, self.grid.half)}"/></g>'
                + self.during(f"{name}w", k, self.pills(words, self.place.sky - 46, kit.PINK, begin + .1, locked)[0], 0, -.2))

    def trade(self) -> str:
        """Two cells trade households. What stays fixed hangs above them."""
        k, out = CENSUS - 1, self.grid.trade(self.x, self.y)
        for n, (cell, other, color) in enumerate((((1, 4), (4, 1), kit.RESTORED), ((4, 1), (1, 4), kit.PUBLISHED))):
            (a, b), (c, d) = self.above(*cell, 92), self.above(*other, 92)
            for turn in range(3):
                out += path(f"M{num(a)} {num(b)}Q{num((a + c) / 2)} {num(min(b, d) - 120 + 74 * n)} {num(c)} {num(d)}", color, 15,
                            f'pathLength="100" class="walk motion"{late(self.start[k] + 1 + turn * 1.2 + n * .5)}')
        return self.during("g", k, out + self.pills(FIXED, self.place.sky - 46, kit.GREEN, self.start[k] + .3, True)[0], .2, -.1)

    def finish(self, k: int) -> str:
        x, y = self.x, self.place.sky - 8
        self.clock.add(f"tick{k}", [(self.start[k] + .3, "stroke-dashoffset:100"), (self.start[k] + 1, "stroke-dashoffset:0")], "ease-out", "stroke-dasharray:100 100;")
        return self.during(f"d{k}", k, point(x, y, 64, kit.GREEN, 'fill-opacity=".14"') + point(x, y, 47, kit.BACKGROUND, f'stroke="{kit.GREEN}" stroke-width="5"')
                           + path(f"M{num(x - 20)} {num(y + 1)}l14 15l27 -31", kit.GREEN, 8, f'pathLength="100" class="tick{k}"'), .2, -.1, still=k == CENSUS)

    def network(self) -> str:
        """What the map knows about the houses runs through the network, and the number of residents comes back to every house."""
        begin, place, small = self.start[6], self.place, self.place.small - 1
        layers = [[(where, place.sky + (n - (count - 1) / 2) * place.node) for n in range(count)] for where, count in zip(place.network, NETWORK)]
        (out_x, out_y), homes = layers[-1][0], [self.above(i, j) for i, j in ((0, 2), (1, 2), (2, 2), (3, 2), (4, 1))]
        edges = ["".join(f"M{num(a)} {num(b)}L{num(c)} {num(d)}" for a, b in left for c, d in right) for left, right in zip(layers, layers[1:])]
        up = "".join(f"M{num(u)} {num(v)}Q{num((u + a) / 2 - 50)} {num(b + 60)} {num(a)} {num(b)}" for (a, b), (u, v) in zip(layers[0], homes))
        down = "".join(f"M{num(out_x)} {num(out_y)}L{num(u)} {num(v)}" for u, v in (self.above(i, j) for i, j, _ in TOLD))
        out = path(up + "".join(edges), kit.VIOLET, 1.4, 'stroke-opacity=".45"') + f'<g class="pop"{late(begin + 3.5)}>{path(down, kit.RESTORED, 1.5, "stroke-opacity=" + chr(34) + ".4" + chr(34))}</g>'
        for wave in range(4):
            for n, d in enumerate((up, *edges)):
                out += path(d, SPARK, 9, f'class="run motion"{late(begin + 1.2 + wave * .6 + n * .42)}')
        out += path(down, "#fff", 9, f'class="run motion"{late(begin + 3.6)}') + path(down, "#fff", 9, f'class="run motion"{late(begin + 4.2)}')
        for n, layer in enumerate(layers):
            color, r = (kit.PUBLISHED, 8.5) if n == 0 else (kit.RESTORED, 13) if n == len(layers) - 1 else (kit.VIOLET, 8.5)
            out += "".join(point(u, v, r, kit.BACKGROUND, f'stroke="{color}" stroke-width="3"') + point(u, v, num(r * .4), color) for u, v in layer)
        out += "".join(text(word, u - 20, v + 7, small, kit.MUTED, anchor="end") for word, (u, v) in zip(KNOWN, layers[0]))
        told = ""
        for i, j, residents in TOLD:
            u, v = self.above(i, j, 30 + 5 * int(HEIGHTS[j][i]))
            told += (f'<g class="pop"{late(begin + 4.5 + (i + j) * .06)}>' + box(u - 23, v - small - 3, 46, small + 12, kit.BACKGROUND, 9, f'stroke="{kit.RESTORED}" stroke-width="2"')
                     + text(str(residents), u, v, small + 2, kit.TEXT, 500, "middle") + "</g>")
        return (self.during("b", 6, out + text("residents", out_x + 24, out_y + 7, small, kit.RESTORED, 500), .7, -.2)
                + self.during("m", 6, told, 4.2, .2))

    def years(self) -> str:
        """The years pass while people leave and others take their place."""
        begin, x, y, wide = self.start[7], self.x, self.place.sky - 46, self.place.names > 0
        size, step = (40, 128) if wide else (46, 146)
        left, rail = x - 1.5 * step, f"M{num(x - 1.5 * step)} {num(y + 28)}H{num(x + 1.5 * step)}"
        self.clock.add("pass", [(begin + .8, "stroke-dashoffset:100"), (begin + 5.4, "stroke-dashoffset:0")], "linear", "stroke-dasharray:100 100;")
        out = path(rail, kit.LINE, 4) + path(rail, kit.RESTORED, 5, 'pathLength="100" class="pass"')
        for n in range(4):
            reached, where, year = begin + .8 + n * 4.6 / 3, left + n * step, str(2022 + n)
            self.clock.window(f"y{n}", reached - .2, self.start[8] - .1, .3)
            out += text(year, where, y, size, DIM, 500, "middle") + f'<g class="y{n}">{text(year, where, y, size, kit.TEXT, 500, "middle")}</g>'
            out += point(where, y + 28, 8, kit.BACKGROUND, f'stroke="{kit.RESTORED}" stroke-width="3"')
        small, at = self.place.small, 0.0
        names = (("students", STUDENT), ("others", FAMILY), ("into new homes", NEWCOMER))
        at = x - sum(30 + kit.text_width(name, small) + 26 for name, _ in names) / 2 + 13
        for name, color in names:
            out += point(at + 7, y + 66, 7, color) + text(name, at + 24, y + 73, small, kit.MUTED)
            at += 56 + kit.text_width(name, small)
        sides = x - 10.6 * self.grid.a, x + 10.6 * self.grid.a
        for n, (cell, side, color, leaves) in enumerate(MOVES):
            (u, v), (w, z) = self.above(*cell), (sides[side], self.y - 64 + 26 * (n % 4))
            (a, b), (c, d) = ((u, v), (w, z)) if leaves else ((w, z), (u, v))
            curve = f"M{num(a)} {num(b)}Q{num((u + w) / 2)} {num(min(v, z) - 84)} {num(c)} {num(d)}"
            out += path(curve, color, 1.4, 'stroke-opacity=".25" stroke-dasharray="3 7"')
            out += "".join(path(curve, color, 13, f'pathLength="100" class="walk motion"{late(begin + .7 + n * .33 + person * .2)}') for person in range(3))
        return self.during("q", 7, out, .1, -.1)

    # ---- the words --------------------------------------------------------------------------------------------------------------

    def badge(self, x: float, y: float, r: float, stop: Stop, size: float) -> str:
        """Number of a step, or the check mark of a finish, on its color."""
        sign = (text(stop.mark, x, y + size * .36, size, kit.BACKGROUND, 500, "middle") if stop.mark
                else path(f"M{num(x - r * .42)} {num(y + r * .04)}l{num(r * .3)} {num(r * .32)}l{num(r * .56)} {num(-r * .66)}", kit.BACKGROUND, num(r * .2)))
        return point(x, y, num(r), stop.color) + sign

    def panel(self) -> str:
        (x, y, wide), (title, words, number, unit), out = self.place.panel, self.place.sizes, ""
        for k, stop in enumerate(self.stations):
            inset, r, lines = title * 1.9, title * .72, kit.wrap(stop.title, title, wide - title * 1.9, 500)
            body = self.badge(x + r, y - title * .34, r, stop, title * .78) + kit.lines(lines, x + inset, y, title, kit.TEXT, 500, spacing=1.16)
            if k >= CENSUS:
                body += text("15 May 2022" if k == CENSUS else "optional", x + inset, y - title * 1.2, unit * .92, stop.color, 500)
            body += kit.lines(kit.wrap(stop.words, words, wide), x, y + (len(lines) - 1) * title * 1.16 + words * 1.95, words, "#c8d0e6", spacing=1.34)
            low, big = y + self.place.below, min(number, number * wide / kit.text_width(stop.number, number, 500))
            body += text(stop.number, x, low, big, stop.color, 500) + kit.lines(kit.wrap(stop.unit, unit, wide), x, low + unit * 1.55, unit, kit.MUTED, spacing=1.3)
            out += self.during(f"p{k}", k, body, .15 if k else 0, -.3, .3, k == CENSUS)
        return out

    def line(self) -> str:
        """All stops. What is reached lights up, and the way to 2025 is dashed."""
        (left, right, y), names, last = self.place.line, self.place.names, len(self.stations) - 1
        spots, size, out = [left + k * (right - left) / last for k in range(last + 1)], 22 if names else 26, ""
        dash = 'stroke-dasharray="2 11" '
        out += path(f"M{num(spots[0])} {num(y)}H{num(spots[CENSUS])}", kit.LINE, 5) + path(f"M{num(spots[CENSUS])} {num(y)}H{num(spots[-1])}", DIM, 5, dash)
        for k in range(1, last + 1):
            begin, whole = self.start[k], self.clock.whole
            self.clock.add(f"l{k}", [(begin - .5, "opacity:0"), (begin, "opacity:1"), (whole - .8, "opacity:1"), (whole - .4, "opacity:0")])
            out += path(f"M{num(spots[k - 1])} {num(y)}H{num(spots[k])}", self.stations[k].color, 5, (dash if k > CENSUS else "") + f'class="l{k}"')
        for k, (x, stop) in enumerate(zip(spots, self.stations)):
            r = (17 if stop.mark else 23) if names else (20 if stop.mark else 27)
            out += point(x, y, r, kit.PANEL, f'stroke="{DIM}" stroke-width="2.5"') + (text(stop.mark, x, y + 8, size, kit.MUTED, 500, "middle") if stop.mark else "")
            out += f'<g class="l{k}">{self.badge(x, y, r, stop, size)}</g>' if k else self.badge(x, y, r, stop, size)
            now = point(x, y, r + 9, stop.color, 'fill-opacity=".22"')
            if names:
                words = kit.wrap(stop.label, names, 112, 500)
                out += kit.lines(words, x, y + 48, names, kit.MUTED, 500, "middle", 1.18)
                now += kit.lines(words, x, y + 48, names, kit.TEXT, 500, "middle", 1.18)
            out += self.during(f"n{k}", k, now, 0, -.2)
        middle = (spots[CENSUS] + spots[-1]) / 2
        if names:
            return out + text("optional", middle, y - 34, 22, kit.MUTED, 400, "middle")
        return (out + text("2022", spots[CENSUS], y + 60, 28, kit.TEXT, 500, "middle") + text("2025", spots[-1] + 4, y + 60, 28, kit.TEXT, 500, "middle")
                + text("optional", middle, y + 60, 26, kit.MUTED, 400, "middle"))


def journey(cell: dict, release: dict, topics: dict, tables: list[dict], homes: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """``cell`` is the example of the figure ``regression``, the other tables hold the large numbers."""
    wide, place = width == kit.WIDE, LAYOUTS[width]
    stations = stops(release, topics, tables, homes)
    trip = Journey(stations, place)
    ring, threads = trip.noise(cell["deviations"])
    head = (text(" ".join(TITLE), 36, 60, 38, kit.TEXT, 500) + text("Illustration  /  one square kilometer", width - 36, 59, 23, kit.MUTED, anchor="end") if wide
            else kit.lines(TITLE, 36, 68, 42, kit.TEXT, 500, spacing=1.2))
    body = [head, trip.grid.plate(place.x, place.y, "#4a5c94"), trip.edge(), ring, trip.origin(), trip.ground(), trip.census_cells(),
            trip.houses(), trip.later_cells(),
            threads, trip.hidden(), trip.sums("s", 3, SCALES, False), trip.trade(), trip.finish(CENSUS), trip.network(), trip.years(),
            trip.sums("v", 8, COUNTED, True), trip.finish(9), trip.panel(), trip.line()]
    beam = (f'<linearGradient id="beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{kit.PUBLISHED}" stop-opacity=".04"/>'
            f'<stop offset="1" stop-color="{kit.PUBLISHED}" stop-opacity=".24"/></linearGradient>')
    description = ("One square kilometer passes ten stops. " + " ".join(f"{s.title}: {s.words} {s.number} {s.unit}." for s in stations)
                   + " The last four stops are optional.")
    return (kit.document(width, place.height, " ".join(TITLE), description, trip.clock.css, body, beam + "".join(trip.grid.symbols.values())),
            {"steps": [s.title for s in stations if s.mark], "numbers": {s.title: s.number for s in stations}, "seconds": round(trip.clock.whole, 1)})
