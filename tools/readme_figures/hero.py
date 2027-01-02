"""The title figure and the number strip.

Title figure: Germany seen from the south with one column per square of 10 km. It runs through four tables of the census that the
transport model of Greater Braunschweig reads from the cells. Blue is what the 100 m cells of a square publish, orange the rest of the
published 10 km number, which the harmonization puts back into the cells. The height of a column grows with the square root of its
share in Germany, so that rural squares stay visible next to Berlin and all tables have one scale; the two colors divide it in proportion.

From one table to the next, a light crosses the country from south to north. Under it, the columns duck and come up again as the next
table, the old orange parts are blown away and the new ones drop into place. Meanwhile the country turns a little to and fro. For small
angles, a turn moves every row of squares sideways and tilts the whole map, so that it needs one shift per row and no second drawing.

Every moving element costs time on a phone. Therefore a row holds its four tables side by side, like the pictures of a film, and is one
element for the blue and two for the orange parts: what is not shown lies outside the figure.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from tools.readme_figures import svgkit as kit
from tools.readme_figures.svgkit import box, loop, num, path, point, text

EACH = 5.0  # seconds per table
WAVE = 1.5  # seconds that the light takes from the southernmost to the northernmost row
START = 3.6  # seconds of the loop that have passed when the figure appears: its first table is complete
TURN = 0.13  # largest turn of the country to either side, in radians
FALL, RISE = 150, 64  # px that the new orange parts drop and the old ones fly
FINE = 5  # drawing units per pixel in the rows, so that whole numbers are precise enough
ASIDE = 1500 * FINE  # from one table of a row to the next, more than the width of the figure
FLOOR = 350  # px from the middle of the country to either end of the light
Square = tuple[int, ...]  # x and y in units of 10 km, then for each table the count in the 10 km table and in the 100 m cells

# In the order of ``extract.HERO_TABLES``, from the smallest to the largest restored share.
TABLES = {"residents": "Residents by age", "households": "Households by size", "buildings": "Buildings by type", "dwellings": "Dwellings by floor area"}
LOOP = EACH * len(TABLES)
STILL = 1  # the table that a reader without motion sees


@dataclass(frozen=True)
class View:
    """Pinhole camera looking north, map units of 10 km to pixels, and the places of the texts."""
    width: int
    height: int
    target: tuple[float, float]
    center: tuple[float, float]
    distance: float
    elevation: float
    focal: float
    tallest: float  # px of the fullest square
    title: tuple[float, float, float]
    claim: tuple[tuple[str, ...], float]
    table: tuple[float, float]  # left edge and line of the name of the table
    counts: tuple[tuple[float, float], tuple[float, float]]  # upper left corners of the two numbers
    bars: tuple[float, float]  # line and width of the bars that count the tables
    note: tuple[float, float]  # line and type size

    def project(self, x: float, y: float) -> tuple[float, float, float]:
        depth = self.distance + (y - self.target[1]) * math.cos(self.elevation)
        return (self.center[0] + self.focal * (x - self.target[0]) / depth,
                self.center[1] - self.focal * (y - self.target[1]) * math.sin(self.elevation) / depth, self.focal / depth)


VIEWS = {
    kit.WIDE: View(1280, 720, (435.5, 311.5), (910, 384), 210, math.radians(41), 1940, 120, (52, 128, 100),
                   (("Harmonized census grids", "for Germany"), 286), (56, 418), ((56, 446), (56, 542)), (640, 440), (686, 21)),
    kit.PHONE: View(720, 1270, (435.5, 311.5), (360, 640), 210, math.radians(44), 2020, 120, (32, 122, 108),
                    (("Harmonized census grids for Germany",), 246), (36, 1046), ((36, 1076), (366, 1076)), (1186, 648), (1236, kit.SMALL)),
}


def _at(second: float, whole: float = LOOP) -> str:
    return num(100 * second / whole, 2) + "%"


def _changes(name: str, change: Callable[[int, int], list[tuple[float, str]]]) -> str:
    """Keyframes of a loop through all tables. ``change(before, now)`` lists the seconds and states of one change, and
    the last state holds until the next one."""
    steps = [(now * EACH + second, state) for now in range(len(TABLES)) for second, state in change((now - 1) % len(TABLES), now)]
    steps = sorted((second % LOOP, state) for second, state in steps)
    around = "" if steps[0][0] == 0 else f"0%{{{steps[-1][1]}}}"
    return f"@keyframes {name}{{{around}" + "".join(f"{_at(second)}{{{state}}}" for second, state in steps) + f"100%{{{steps[-1][1]}}}}}"


def _motion(view: View, south: int, north: int) -> str:
    """CSS of everything that moves except the rolling digits. At the second ``--d`` the light reaches a row, and its orange parts
    follow at ``--r``, a little later by chance, so that they come down like rain and not like a curtain."""
    curve = "animation-timing-function:"
    soft, out, drop = curve + "ease-in-out", curve + "ease-out", curve + "cubic-bezier(.5,0,.9,.55)"
    blue = lambda table, tall: f"transform:translateX({-table * ASIDE}px) scaleY({num(tall, 2)})"
    orange = lambda table, high, light: f"transform:translate({-table * ASIDE}px,{-high * FINE}px);opacity:{light}"
    css = _changes("b", lambda before, now: [
        (0, f"{blue(before, 1)};{curve}ease-in"), (.17, blue(before, 0)), (.18, f"{blue(now, 0)};{out}"),
        (.52, f"{blue(now, 1.28)};{soft}"), (.92, f"{blue(now, .95)};{soft}"), (1.26, blue(now, 1))])
    css += _changes("o", lambda before, now: [
        (0, f"{orange(before, 0, 1)};stroke:{kit.RESTORED};{out}"), (.66, f"{orange(before, RISE, 0)};stroke:{kit.RESTORED}"),
        (.67, f"{orange(now, FALL, 0)};stroke:#fff"), (.84, f"{orange(now, FALL, 0)};stroke:#fff;{drop}"), (1.34, f"{orange(now, 0, 1)};stroke:#fff0d2;{out}"),
        (1.46, f"{orange(now, 5, 1)};stroke:#ffe0ae;{curve}ease-in"), (1.58, f"{orange(now, 0, 1)};stroke:#ffd08a"), (2.1, f"{orange(now, 0, 1)};stroke:{kit.RESTORED}")])
    css += f".b,.o{{animation:b {num(LOOP)}s linear calc(var(--d) - {num(START, 2)}s) infinite both;transform:translateX({-STILL * ASIDE}px)}}"
    css += f".o{{animation-name:o;animation-delay:calc(var(--r) - {num(START, 2)}s)}}.u{{animation-delay:calc(var(--r) - {num(START - .21, 2)}s)}}"
    # The light: a glow in the air, and below it the floor of the row that it has reached.
    middle = lambda part: num(view.project(0, south + .5 + (north - south) * part)[1] - view.center[1])
    front = [(0, 0, 0), *((.06 + WAVE * part, part, light) for part, light in ((0, .5), (.12, 1), (.25, 1), (.5, 1), (.75, 1), (.88, 1), (1, 0)))]
    css += ("@keyframes w{" + "".join(f"{_at(second, EACH)}{{transform:translateY({middle(part)}px);opacity:{light}}}" for second, part, light in front)
            + f"100%{{transform:translateY({middle(1)}px);opacity:0}}}}.w{{animation:w {num(EACH)}s linear {num(-START, 2)}s infinite both}}"
            f"@keyframes f{{0%{{opacity:0}}{_at(.1, EACH)}{{opacity:.95}}{_at(.75, EACH)},100%{{opacity:0}}}}"
            f".f{{opacity:0;animation:f {num(EACH)}s linear calc(var(--d) - {num(START, 2)}s) infinite both}}")
    # The turn is fastest under the light, and the rows, the tilt and the distance share one clock.
    clock = num(1 - EACH / 2 - START, 2) + "s infinite"
    swing = f"{num(EACH)}s cubic-bezier(.45,.05,.55,.95) {clock} alternate both"
    css += (f"@keyframes s{{from{{transform:translateX(calc(var(--a)*-1))}}to{{transform:translateX(var(--a))}}}}.s{{animation:s {swing}}}"
            f"@keyframes k{{from{{transform:skewY(var(--k))}}to{{transform:skewY(calc(var(--k)*-1))}}}}.k{{animation:k {swing}}}"
            f"@keyframes z{{0%,100%{{transform:scale(1.035)}}50%{{transform:scale(.985)}}}}.z{{animation:z {num(EACH)}s ease-in-out {clock} both}}")
    # The name of a table, and the bar that fills while it is shown.
    name = lambda *steps: "".join(f"{_at(second)}{{{state}}}" for second, state in steps)
    low, high = "opacity:0;transform:translateY(30px)", "opacity:0;transform:translateY(-30px)"
    css += loop("t", f"0%{{{low}}}" + name((.25, f"{low};{curve}cubic-bezier(.2,.8,.2,1)"), (.95, "opacity:1;transform:none"), (EACH + .05, f"opacity:1;transform:none;{curve}ease-in"),
                                           (EACH + .5, high)) + f"100%{{{high}}}", f"{num(LOOP)}s linear")
    css += loop("q", "0%{transform:scaleX(0);opacity:1}" + name((.3, "transform:scaleX(0);opacity:1"), (EACH + .1, "transform:none;opacity:1"), (EACH + .6, "transform:none;opacity:0"))
                + "100%{transform:none;opacity:0}", f"{num(LOOP)}s linear", "transform-box:fill-box;")
    return css + "".join(f".c{table}{{animation-delay:{num(table * EACH - START, 2)}s}}" for table in range(len(TABLES)))


def _country(squares: list[Square], view: View) -> str:
    """The rows of squares from the back to the front, each with its floor and the columns of all tables."""
    totals = [sum(s[2 + 2 * table] for s in squares) for table in range(len(TABLES))]
    root = lambda s, table: math.sqrt(s[2 + 2 * table] / totals[table])
    scale = view.tallest / max(root(s, table) for s in squares for table in range(len(TABLES)))
    rows: dict[int, list[Square]] = {}
    for square in squares:
        rows.setdefault(square[1], []).append(square)
    south, north = min(rows), max(rows)
    out = []
    for y in sorted(rows, reverse=True):
        _, line, pitch = view.project(0, y + .5)
        places = [(round((view.project(s[0] + .5, y + .5)[0] - view.center[0]) * FINE), s) for s in sorted(rows[y])]
        floor, half = "", pitch * FINE / 2
        for k, (left, s) in enumerate(places):  # one stroke per piece of land without a gap
            floor += f"M{num(left - half, 0)} 0" if not k or s[0] != places[k - 1][1][0] + 1 else ""
            floor += f"H{num(left + half, 0)}" if k + 1 == len(places) or places[k + 1][1][0] != s[0] + 1 else ""
        film = ["", "", ""]  # published, and the restored parts in two halves that drop one after the other
        for table in range(len(TABLES)):
            strokes = ["", "", ""]
            for left, s in places:
                count, visible = s[2 + 2 * table], s[3 + 2 * table]
                tall = scale * root(s, table) * pitch * view.distance / view.focal * FINE
                blue = round(tall * min(visible, count) / count) if count else 0
                rest = round(tall) - blue
                strokes[0] += f"M{left} 0v{-blue}" if blue else ""
                strokes[1 + (s[0] * 7 + y * 13) % 5 % 2] += f"M{left} {-blue}v{-rest}" if rest else ""
            place = f' transform="translate({table * ASIDE})"' if table else ""
            film = [done + (f'<path{place} d="{stroke}"/>' if stroke else "") for done, stroke in zip(film, strokes)]
        aside, reached = -TURN * (y + .5 - view.target[1]) * pitch * FINE, (y - south) / (north - south) * WAVE
        out.append(f'<g transform="translate(0 {num(line - view.center[1])}) scale({num(1 / FINE, 2)})" stroke-width="{num(pitch * .55 * FINE)}"><g class="s" '
                   f'style="--a:{num(aside, 0)}px;--d:{num(reached, 2)}s;--r:{num(reached + y * 37 % 7 * .03, 2)}s"><path class="f" stroke="#c4e9ff" stroke-width="{num(pitch * .42 * FINE)}" d="{floor}"/>'
                   f'<g class="b" stroke="url(#seen)">{film[0]}</g>' + "".join(f'<g class="{name}" stroke="{kit.RESTORED}">{part}</g>' for name, part in (("o", film[1]), ("o u", film[2])) if part)
                   + "</g></g>")
    tilt = num(math.degrees(math.atan(TURN * math.sin(view.elevation))), 2)
    return (f'<g transform="translate({view.center[0]} {view.center[1]})"><g class="z"><g class="k" style="--k:{tilt}deg">{"".join(out)}<g class="w motion">'
            f'<ellipse rx="{FLOOR}" ry="54" fill="url(#glare)"/><path stroke="url(#edge)" stroke-width="3" d="M{-FLOOR} 0H{FLOOR}"/></g></g></g></g>')


def _symbol(key: str) -> str:
    """A line drawing of 44 px for each table."""
    ring = f'stroke="{kit.TEXT}" stroke-width="3"'
    return {"residents": point(15, 9, 6, "none", ring) + path("M4 40v-9q0 -11 11 -11t11 11v9", kit.TEXT) + point(34, 20, 4.5, "none", ring) + path("M32 30q9 -2 9 7v3", kit.TEXT),
            "households": path("M3 20L22 4l19 16M8 17v23h28v-23", kit.TEXT) + point(22, 21, 4.2, kit.TEXT) + path("M14.5 34q0 -6.5 7.5 -6.5t7.5 6.5", kit.TEXT),
            "buildings": path("M6 40V6h20v34M26 18h13v22M2 40h40", kit.TEXT) + path("M13 14v0M19 14v0M13 22v0M19 22v0M13 30v0M19 30v0M33 26v0M33 33v0", kit.TEXT, 3.6),
            "dwellings": path("M4 4h36v36H24M14 40H4V4M4 22h14M26 22h14M26 4v10", kit.TEXT) + path("M14 40a10 10 0 0 1 10 -10v10", kit.TEXT, 2.4)}[key]


def _wheels(name: str, values: list[float], x: float, y: float, size: float, roll: Callable) -> tuple[str, str]:
    """A number in millions whose digits roll from table to table. ``roll(before, now)`` lists the seconds, digits and curves of a change."""
    written = [f"{value / 1e6:.1f}" for value in values]
    if len({len(value) for value in written}) > 1:
        raise ValueError(f"the numbers {written} need the same number of digits")
    css, out, cell, high, first = "", "", size * .567, round(size * 1.1), x
    place = lambda digit: f"transform:translateY({-int(digit) * high}px)"
    for i, signs in enumerate(zip(*written)):
        if signs[0] == ".":
            out += text(".", x, y, size, kit.TEXT, 500)
            x += size * .27
            continue
        css += _changes(f"{name}{i}", lambda before, now: [(second + .07 * i, f"{place(digit)};animation-timing-function:{curve}") for second, digit, curve in roll(signs[before], signs[now])])
        css += f".{name}{i}{{{place(signs[STILL])};animation:{name}{i} {num(LOOP)}s linear {num(-START, 2)}s infinite both}}"
        wheel = "".join(f'<use href="#n{digit}" y="{digit * high}"/>' for digit in range(10))
        out += (f'<svg x="{num(x)}" y="{num(y - size * .9)}" width="{num(cell)}" height="{high}"><g transform="translate({num(cell / 2)} {num(size * .9)})" fill="{kit.TEXT}">'
                f'<g class="{name}{i}">{wheel}</g></g></svg>')
        x += cell
    out += f'<rect class="motion" x="{num(first)}" y="{num(y - size * .9)}" width="{num(x - first)}" height="{high}" fill="url(#rim)"/>'
    return css, out + text("million", x + size * .24, y, size, kit.TEXT, 500)


def _fade(name: str, where: str, *stops: tuple[float, str, float], kind: str = "linear") -> str:
    inner = "".join(f'<stop offset="{num(offset, 2)}" stop-color="{color}" stop-opacity="{num(strength, 2)}"/>' for offset, color, strength in stops)
    return f'<{kind}Gradient id="{name}" {where}>{inner}</{kind}Gradient>'


def hero(squares: list[Square], width: int = kit.WIDE) -> tuple[str, dict]:
    view, wide = VIEWS[width], width == kit.WIDE
    total = {key: sum(s[2 + 2 * table] for s in squares) for table, key in enumerate(TABLES)}
    seen = {key: sum(min(s[2 + 2 * table], s[3 + 2 * table]) for s in squares) for table, key in enumerate(TABLES)}
    css = _motion(view, min(s[1] for s in squares), max(s[1] for s in squares))
    body = [f'<rect width="{view.width}" height="{view.height}" fill="url(#glow)"/>', _country(squares, view)]
    x, y, size = view.title
    # The name of the finished grids, with the year in the color of what they restore.
    below, year_size = (100, 96) if wide else (74, 66)
    body += [text("CleanCensus", x, y, size, kit.TEXT, 500), text("2022", x, y + below, year_size, kit.RESTORED, 300), kit.lines(view.claim[0], x + 4, view.claim[1], 38)]
    (left, line), (bar, run) = view.table, view.bars
    step = (run + 12) / len(TABLES)
    for table, (key, label) in enumerate(TABLES.items()):
        moves = f'c{table}{"" if table == STILL else " motion"}'
        body += [f'<g class="t {moves}"><g transform="translate({left} {line - 36})">{_symbol(key)}</g>{text(label, left + 62, line, 40, kit.TEXT, 500)}</g>',
                 box(left + table * step, bar, step - 12, 6, kit.LINE, 3), box(left + table * step, bar, step - 12, 6, kit.TEXT, 3, f'class="q {moves}"')]
    glide = "cubic-bezier(.3,0,.15,1)"
    # The published number rolls to the next one. The restored number falls to zero and grows while the orange parts drop.
    counts = (("p", "published in the 100 m cells", list(seen.values()), kit.PUBLISHED, lambda before, now: [(.4, before, glide), (1.5, now, "linear")]),
              ("r", "restored by the harmonization", [total[key] - seen[key] for key in TABLES], kit.RESTORED,
               lambda before, now: [(.1, before, "ease-in-out"), (.6, 0, "linear"), (1.1, 0, glide), (2.9, now, "linear")]))
    for (name, words, values, color, roll), (x, y) in zip(counts, view.counts):
        styles, digits = _wheels(name, values, x + 24, y + 34, 46, roll)
        css += styles
        body.append(f'<rect x="{x}" y="{y}" width="8" height="74" rx="4" fill="{color}"/>{digits}{text(words, x + 24, y + 69, 26 if wide else 22, kit.MUTED)}')
    body.append(text("Inputs of our transport model, one column per 10 km square", left, *view.note, kit.MUTED))
    across = lambda end: f'gradientUnits="userSpaceOnUse" x1="{-end}" y1="0" x2="{end}" y2="0"'
    light, back = kit.PUBLISHED, kit.BACKGROUND
    defs = (_fade("seen", f'gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="{-view.tallest * FINE}"', (0, "#1d5f9e", 1), (.25, light, 1), (1, "#d8f0ff", 1))
            + _fade("glow", f'gradientUnits="userSpaceOnUse" cx="{view.center[0]}" cy="{view.center[1]}" r="520"', (0, "#26336b", .7), (1, back, 0), kind="radial")
            + _fade("edge", across(FLOOR), (0, "#fff", 0), (.5, "#fff", .95), (1, "#fff", 0))
            + _fade("glare", "", (0, "#7fd0ff", .5), (.45, light, .2), (1, light, 0), kind="radial")
            + _fade("rim", 'x1="0" y1="0" x2="0" y2="1"', (0, back, 1), (.2, back, 0), (.8, back, 0), (1, back, 1)) + kit.digits("n", 46))
    listed = ", ".join(f"{seen[key] / 1e6:.1f} of {total[key] / 1e6:.1f} million {label[0].lower() + label[1:]}" for key, label in TABLES.items())
    description = f"Map of Germany with one column per square of 10 km. It runs through four tables. The 100 m cells publish {listed}. The harmonization restores the rest."
    return (kit.document(view.width, view.height, "CleanCensus 2022", description, css, body, defs),
            {"squares": len(squares), "tables": {key: {"in_10km_table": total[key], "published_in_100m_cells": seen[key], "restored": total[key] - seen[key]} for key in TABLES}})


def numbers(grid: dict[str, dict], topics: dict[str, dict], width: int = kit.WIDE) -> tuple[str, dict]:
    """Counters that roll to their value, rest, and roll again: one row on the wide figure, two columns on a phone."""
    items = [(grid["100m"]["cells"], "cells of 100 m"), (grid["1km"]["cells"], "squares of 1 km"),
             (grid["10km"]["cells"], "squares of 10 km"), (len(topics), "census topics")]
    columns = len(items) if width == kit.WIDE else 2
    rows, row_height = -(-len(items) // columns), 196 if width == kit.WIDE else 176
    size, cell, comma, digit_height, seconds = 60, 34.0, 16.0, 70, 16
    step, height = width / columns, rows * row_height
    css = kit.loop("roll", "0%{transform:translateY(0)}14%,94%{transform:var(--to)}100%{transform:translateY(0)}",
                   f"{seconds}s cubic-bezier(.16,.84,.24,1)")
    body = []
    for k, (value, words) in enumerate(items):
        content = f"{value:,}"
        column, row = k % columns, k // columns
        line = row * row_height + row_height / 2 - 4
        x = column * step + (step - sum(comma if c == "," else cell for c in content)) / 2
        if column:
            body.append(f'<path stroke="{kit.LINE}" stroke-width="2" d="M{kit.num(column * step)} {row * row_height + 40}'
                        f'v{row_height - 80}"/>')
        elif row:
            body.append(f'<path stroke="{kit.LINE}" stroke-width="2" d="M40 {row * row_height}H{width - 40}"/>')
        for i, char in enumerate(content):
            if char == ",":
                body.append(f'<use href="#nc" x="{kit.num(x + comma / 2)}" y="{kit.num(line)}" fill="{kit.TEXT}"/>')
                x += comma
                continue
            turns = int(char) + (10 if i % 2 else 0)  # every second digit makes one extra turn
            wheel = "".join(f'<use href="#n{j % 10}" y="{-j * digit_height}"/>' for j in range(turns + 1))
            to = f"translateY({turns * digit_height}px)"
            body.append(f'<svg x="{kit.num(x)}" y="{kit.num(line - 56)}" width="{kit.num(cell)}" height="{digit_height}">'
                        f'<g transform="translate({kit.num(cell / 2)} 56)" fill="{kit.TEXT}"><g class="roll" style="--to:{to};'
                        f'transform:{to};animation-delay:{kit.num(i * 0.07 + k * 0.12, 2)}s">{wheel}</g></g></svg>')
            x += cell
        body.append(kit.text(words, column * step + step / 2, line + 52, kit.LABEL, kit.MUTED, anchor="middle"))
    description = ", ".join(f"{value:,} {words}" for value, words in items)
    return (kit.document(width, height, "Size of the census grid", description, css, body, kit.digits("n", size)),
            {words: value for value, words in items})
