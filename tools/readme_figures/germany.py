"""Maps of Germany with one light per square of 10 km: contradictions between households and residents, and the federal states."""
from __future__ import annotations

from tools.readme_figures import svgkit as kit
from tools.readme_figures.svgkit import box, document, end, loop, num, path, text

Square = tuple[int, int, int, int, int, int]  # x and y in units of 10 km, state, comparable cells, short as published, harmonized
NORTH, WEST = 355, 402  # of the area drawn, in units of 10 km
NORTH_TO_SOUTH = (1, 2, 13, 4, 3, 11, 12, 15, 5, 14, 16, 6, 7, 10, 8, 9)  # official keys of the states

# Share of the brightest color and width of a light by the number of cells, from few to many.
STEPS = (1, 5, 15, 40, 90, 180, 350, 650)
BLUES = ("#1c4f85", "#2160a0", "#2875bd", "#3190dc", "#3fb2ff", "#7accff", "#b4e3ff", "#eaf7ff")
ORANGES = ("#8a5617", "#a4681c", "#c27d24", "#e0952f", "#ffab3d", "#ffc06d", "#ffd9a3", "#fff1dc")


def _lights(squares: list[Square], column: int, pitch: float, colors) -> str:
    """One path per step, with a dot for every square. The area of a dot grows with the number of its cells."""
    out = []
    for i, least in enumerate(STEPS):
        most = STEPS[i + 1] if i + 1 < len(STEPS) else 10**9
        found = [s for s in squares if least <= s[column] < most]
        if not found:
            continue
        middle = sum(s[column] for s in found) / len(found)
        width = min(pitch * 1.12, max(1.3, pitch * 0.05 * middle**0.5 + 0.9))
        dots = "".join(f"M{num((s[0] - WEST + 0.5) * pitch)} {num((NORTH - s[1] + 0.5) * pitch)}h0" for s in found)
        out.append(f'<path fill="none" stroke="{colors[i]}" stroke-width="{num(width)}" stroke-linecap="round" d="{dots}"/>')
    return "".join(out)


def _ground(squares: list[Square], pitch: float) -> str:
    dots = "".join(f"M{num((s[0] - WEST + 0.5) * pitch)} {num((NORTH - s[1] + 0.5) * pitch)}h0" for s in squares)
    return f'<path fill="none" stroke="#16204a" stroke-width="{num(pitch * 0.55)}" stroke-linecap="round" d="{dots}"/>'


def _house(x: float, y: float, color: str, people: int, scale: float = 1.0) -> str:
    """A house with its residents, as in the figure of the household mix."""
    out = path("M-30 -5L0 -27 30 -5V26H-30Z", color, 2.6, 'fill-opacity=".12"').replace('fill="none"', f'fill="{color}"', 1)
    for k in range(people):
        at = (k - (people - 1) / 2) * 13.5
        out += f'<circle cx="{num(at)}" cy="0" r="4.6" fill="{color}"/>' + path(f"M{num(at - 4)} 16v-4q4 -8 8 0v4", color, 2.6)
    return f'<g transform="translate({num(x)} {num(y)}) scale({num(scale, 2)})">{out}</g>'


SECONDS = 13.0


def contradictions(squares: list[Square], width: int = kit.WIDE) -> tuple[str, dict]:
    """A light crosses Germany. Behind it, the households fit the residents in nearly every cell."""
    wide = width == kit.WIDE
    before, after, cells = (sum(s[i] for s in squares) for i in (4, 5, 3))
    pitch, left, top = (8.4, 30, 22) if wide else (9.6, 36, 268)
    across, down = 67 * pitch, 88 * pitch
    height = down + 2 * top if wide else top + down + 372
    span = across + 40
    percent = lambda second: num(100 * second / SECONDS, 2) + "%"
    start, stop, leave = 1.6, 6.6, 12.0
    # The harmonized map lies in a window that opens from the west. Its content moves against the window and stays in place.
    css = loop("w", f"0%,{percent(start)}{{transform:translateX({num(-span)}px);animation-timing-function:cubic-bezier(.45,.05,.55,.95)}}"
                    f"{percent(stop)},{percent(leave)}{{transform:none}}{percent(leave + .9)},100%{{transform:translateX({num(-span)}px)}}", f"{num(SECONDS)}s linear")
    css += loop("c", f"0%,{percent(start)}{{transform:translateX({num(span)}px);animation-timing-function:cubic-bezier(.45,.05,.55,.95)}}"
                     f"{percent(stop)},{percent(leave)}{{transform:none}}{percent(leave + .9)},100%{{transform:translateX({num(span)}px)}}", f"{num(SECONDS)}s linear")
    css += loop("l", f"0%,{percent(start - .4)}{{opacity:0}}{percent(start + .2)},{percent(stop - .3)}{{opacity:1}}{percent(stop + .3)},{percent(leave)}{{opacity:0}}"
                     f"{percent(leave + .2)}{{opacity:.7}}{percent(leave + .9)},100%{{opacity:0}}", f"{num(SECONDS)}s linear", "opacity:0;")
    css += loop("k", f"0%,{percent(start + .8)}{{opacity:.14}}{percent(stop)},{percent(leave)}{{opacity:1}}{percent(leave + .9)},100%{{opacity:.14}}", f"{num(SECONDS)}s linear")
    body = [f'<rect width="{width}" height="{num(height)}" fill="url(#glow)"/>',
            f'<g transform="translate({left} {top})">{_ground(squares, pitch)}{_lights(squares, 4, pitch, BLUES)}</g>',
            f'<g class="w"><svg x="{left - 20}" y="{top - 12}" width="{num(span)}" height="{num(down + 24)}"><g class="c">'
            f'<rect width="{num(span)}" height="{num(down + 24)}" fill="{kit.BACKGROUND}"/><rect width="{num(span)}" height="{num(down + 24)}" fill="url(#calm)"/>'
            f'<g transform="translate(20 12)">{_ground(squares, pitch)}{_lights(squares, 5, pitch, ORANGES)}</g></g></svg>'
            f'<g class="l motion"><rect x="{num(left - 20 + span - 90)}" y="{top - 12}" width="90" height="{num(down + 24)}" fill="url(#front)"/>'
            f'<rect x="{num(left - 20 + span - 2)}" y="{top - 12}" width="3" height="{num(down + 24)}" fill="#fff" fill-opacity=".9"/></g></g>']

    def count(x, y, value, color, words, motion=""):
        return (f'<g{motion}><rect x="{x}" y="{y - 56}" width="8" height="{60 + 34 * len(words)}" rx="4" fill="{color}"/>' + text(f"{value:,}", x + 28, y, 68, kit.TEXT, 500)
                + kit.lines(words, x + 30, y + 42, 27, kit.MUTED) + "</g>")

    if wide:
        x = 690
        body += [text("Where households", x, 84, 44, kit.TEXT, 500), text("and residents contradict", x, 136, 44, kit.TEXT, 500),
                 count(x, 262, before, kit.PUBLISHED, ("cells short by more than five", "residents as published")),
                 count(x, 452, after, kit.RESTORED, ("cells after the harmonization",), ' class="k"')]
        y = 588
        body += [box(x, y - 52, 560, 118, kit.PANEL, 18), *(_house(x + 48 + 68 * i, y + 8, kit.PUBLISHED, 4, .9) for i in range(3)),
                 text("need 12 residents.", x + 232, y, 26, kit.TEXT), text("With 6 in the cell, 6 are missing.", x + 232, y + 36, 23, kit.MUTED)]
        body.append(kit.lines((f"{cells:,} cells with published residents and", "households, one light per square of 10 km"), x, height - 52, kit.SMALL, kit.MUTED))
    else:
        body += [text("Where households and", 36, 62, 40, kit.TEXT, 500), text("residents contradict", 36, 110, 40, kit.TEXT, 500), kit.lines((f"{cells:,} cells with published residents", "and households, one light per 10 km square"), 36, 158, 25, kit.MUTED)]
        y = top + down + 84
        body += [count(36, y, before, kit.PUBLISHED, ("cells short by more", "than five as published")), count(382, y, after, kit.RESTORED, ("cells after the", "harmonization"), ' class="k"')]
        y += 148
        body += [box(36, y, width - 72, 118, kit.PANEL, 18), *(_house(86 + 72 * i, y + 60, kit.PUBLISHED, 4, .95) for i in range(3)),
                 text("need 12 residents.", 284, y + 52, 27, kit.TEXT), text("With 6 in the cell, 6 are missing.", 284, y + 88, 25, kit.MUTED)]
    cx, cy = left + across / 2, top + down / 2
    defs = (f'<radialGradient id="glow" gradientUnits="userSpaceOnUse" cx="{num(cx)}" cy="{num(cy)}" r="{num(down * .62)}"><stop offset="0" stop-color="#1b2f6b" stop-opacity=".75"/>'
            f'<stop offset="1" stop-color="{kit.BACKGROUND}" stop-opacity="0"/></radialGradient>'
            f'<radialGradient id="calm" gradientUnits="userSpaceOnUse" cx="{num(span / 2)}" cy="{num(down / 2 + 12)}" r="{num(down * .55)}"><stop offset="0" stop-color="#1c2140" stop-opacity=".7"/>'
            f'<stop offset="1" stop-color="{kit.BACKGROUND}" stop-opacity="0"/></radialGradient>'
            '<linearGradient id="front"><stop offset="0" stop-color="#ffd9a3" stop-opacity="0"/><stop offset="1" stop-color="#ffe9c9" stop-opacity=".2"/></linearGradient>')
    description = (f"Map of Germany with one light per square of 10 km. Its area grows with the number of 100 m cells whose household sizes need over five residents more than the cell has. "
                   f"As published, these are {before:,} of {cells:,} cells. After the harmonization, {after:,} are left.")
    return (document(width, height, "Where households and residents contradict", description, css, body, defs),
            {"comparable_cells": cells, "short_by_more_than_five": [before, after], "squares": len(squares)})


def states(squares: list[Square], data: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """The states light up from north to south together with their row in the table."""
    rows = [next(row for row in data["states"] if row[0] == number) for number in NORTH_TO_SOUTH]
    wide = width == kit.WIDE
    each, total = 1.0, len(rows) * 1.0 + 1.5
    percent = lambda second: num(100 * second / total, 2) + "%"
    pitch, left, top = (6.5, 36, 146) if wide else (6.3, 150, 168)
    title = "Every federal state gains"
    line, first = (41, 176) if wide else (52, 836)
    height = first + line * len(rows) + (28 if wide else 60)
    body = [f'<rect width="{width}" height="{height}" fill="url(#glow)"/>', text(title, 36, 55, 36 if wide else 34, kit.TEXT, 500)]
    css = loop("a", f"0%{{opacity:0}}{num(100 * .15 / total, 2)}%,{num(100 * .9 / total, 2)}%{{opacity:1}}{num(100 * 1.15 / total, 2)}%,100%{{opacity:0}}", f"{num(total)}s linear", "opacity:0;")
    body.append(f'<g transform="translate({left} {top})">')
    for i, (number, *_) in enumerate(rows):
        own = [s for s in squares if s[2] == number]
        dots = "".join(f"M{num((s[0] - WEST + 0.5) * pitch)} {num((NORTH - s[1] + 0.5) * pitch)}h0" for s in own)
        body.append(f'<path fill="none" stroke="{("#233a70", "#2b4786")[i % 2]}" stroke-width="{num(pitch * .78)}" stroke-linecap="round" d="{dots}"/>'
                    f'<path fill="none" stroke="{kit.RESTORED}" stroke-width="{num(pitch * .92)}" stroke-linecap="round" class="a motion" style="animation-delay:{num(i * each, 2)}s" d="{dots}"/>')
    body.append("</g>")
    # Columns: name, bar with both shares, gain in the ages.
    x0, xb, run, xr = (500, 806, 196, width - 36) if wide else (36, 316, 176, width - 36)
    most = max(r[3] / r[2] for r in rows)
    heads = ((xb, "Cells short by more than", "five residents", "start"), (xr, "Error of the", "mean age", "end")) if wide else ((xb, "Cells short by", "more than five", "start"), (xr, "Error of the", "mean age", "end"))
    for x, one, two, anchor in heads:
        body += [text(one, x, first - 78, 23, kit.MUTED, anchor=anchor), text(two, x, first - 50, 23, kit.MUTED, anchor=anchor)]
    for i, (_, name, cells, before, after, old, new, *_) in enumerate(rows):
        y = first + i * line
        body.append(f'<rect class="a motion" style="animation-delay:{num(i * each, 2)}s" x="{x0 - 14}" y="{num(y - line * .68)}" width="{xr - x0 + 28}" height="{line - 3}" rx="8" fill="{kit.RESTORED}" fill-opacity=".17"/>')
        body.append(text(name, x0, y, 25 if wide else 23, kit.TEXT))
        a, b = before / cells, after / cells
        body += [box(xb, y - 19, run * a / most, 9, kit.PUBLISHED, 4), box(xb, y - 7, max(4, run * b / most), 9, kit.RESTORED, 4)]
        if wide:
            body += [text(f"{a:.1%}", xb + run + 16, y, 23, kit.PUBLISHED, 500), text(f"{b:.1%}", xb + run + 88, y, 23, kit.RESTORED, 500)]
        else:
            body += [text(f"{b:.1%}", xb + run + 12, y, 22, kit.RESTORED, 500)]
        body.append(end(f"−{100 * (1 - new / old):.1f}%", xr, y, 25 if wide else 23, kit.GREEN))
    legend = height - 34 if not wide else height - 30
    x = 36
    body += [box(x, legend - 17, 22, 17, kit.PUBLISHED, 4), text("Published", x + 32, legend, 23, kit.MUTED), box(x + 158, legend - 17, 22, 17, kit.RESTORED, 4), text("Harmonized", x + 190, legend, 23, kit.MUTED)]
    defs = (f'<radialGradient id="glow" gradientUnits="userSpaceOnUse" cx="{num(left + 33 * pitch)}" cy="{num(top + 44 * pitch)}" r="{num(60 * pitch)}"><stop offset="0" stop-color="#1b2f6b" stop-opacity=".6"/>'
            f'<stop offset="1" stop-color="{kit.BACKGROUND}" stop-opacity="0"/></radialGradient>')
    shares = [r[4] / r[2] for r in rows]
    gains = [1 - r[6] / r[5] for r in rows]
    description = (f"Map of the 16 federal states with two results each. The share of cells whose households need over five residents more than the cell has falls everywhere, to between {min(shares):.1%} and {max(shares):.1%}. "
                   f"The second count of the ages lowers the error of the mean age by {100 * min(gains):.1f} to {100 * max(gains):.1f}%.")
    return document(width, height, title, description, css, body, defs), {"states": [r[1:7] for r in rows]}
