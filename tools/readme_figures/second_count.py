"""How the second age table of the census corrects the ages of a cell."""
from __future__ import annotations

import functools

import numpy as np

from cleancensus.denoise import Noise
from cleancensus.fine_ages import _ATOMS, GROUP_STARTS, refine_ages
from tools.readme_figures import svgkit as kit
from tools.readme_figures.svgkit import box, document, loop, num, text

# An invented new housing area with many young families. The two tables differ in their total because of the census noise.
TEN_YEARS = (13, 4, 6, 19, 9, 4, 4, 0, 0)
FINE = (8, 4, 0, 3, 0, 4, 22, 12, 5, 0, 0)
SECONDS = 14.0


@functools.lru_cache(maxsize=1)
def _cell() -> tuple[np.ndarray, np.ndarray]:
    """Single ages of the cell from the ten-year groups alone, and after the second table."""
    profile = np.interp(np.arange(101), [0, 10, 18, 30, 40, 50, 58, 66, 75, 85, 95, 100], [.95, .9, .85, 1.1, 1.05, 1.05, 1.35, 1.1, .8, .6, .1, .02])
    decade = np.minimum(np.arange(101) // 10, 8)
    first = profile * (np.array(TEN_YEARS, float) / np.bincount(decade, profile))[decade]
    published = np.where(np.array(FINE) > 0, np.array(FINE, float), np.nan)
    return first, refine_ages(first[None], np.array([float(sum(TEN_YEARS))]), published[None], Noise().variance)[0]


def second_count(data: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """The ages lie across on the wide figure and downwards on a phone."""
    wide = width == kit.WIDE
    first, new = _cell()
    group = np.searchsorted(GROUP_STARTS, np.arange(101), side="right") - 1
    sums = [np.bincount(group, a, 11) for a in (first, new)]
    start, step = (48, 11.72) if wide else (176, 8.5)  # place of age 0 and length of a year
    zero, unit = (452, 96) if wide else (174, 168)  # line on which the bars stand, length of a person
    at = lambda age: start + age * step
    percent = lambda second: num(100 * second / SECONDS, 2) + "%"
    body = [text("A second count of the ages", 36, 55, 36 if wide else 34, kit.TEXT, 500),
            text(f"Illustration  /  One 100 m cell with {sum(TEN_YEARS)} residents", 36, 98 if wide else 96, 26 if wide else 24, kit.MUTED)]
    x = width - 440 if wide else 36
    y = 55 if wide else 140
    body += [box(x, y - 19, 24, 20, kit.PUBLISHED, 4), text("Published", x + 36, y, 25, kit.MUTED, 500), box(x + 192, y - 19, 24, 20, kit.RESTORED, 4), text("Estimated ages", x + 228, y, 25, kit.MUTED, 500)]

    def block(low: int, high: int, across: tuple[float, float], words: str, motion: str = "") -> str:
        """A group of ages in one of the two tables with its published number."""
        a, b = at(low), at(high) - 3
        rect = (a, across[0], b - a, across[1] - across[0]) if wide else (across[0], a, across[1] - across[0], b - a)
        mx, my = rect[0] + rect[2] / 2, rect[1] + rect[3] / 2
        size = 30 if min(rect[2:]) > 26 else 23
        return (box(*rect, kit.PUBLISHED, 6, 'fill-opacity=".17"') + (box(*rect, kit.PUBLISHED, 6, motion) if motion else "")
                + text(words, mx, my + size * .35, size, kit.TEXT if words != "–" else kit.MUTED, 500, "middle"))

    def tick(age: int, place: float) -> str:
        return text(str(age), at(age), place, 22, kit.MUTED, anchor="middle") if wide else text(str(age), place, at(age) + 7, 21, kit.MUTED, anchor="end" if place < zero else "start")

    upper, lower = ((164, 214), (490, 540)) if wide else ((74, 150), (560, 636))
    edges = [*range(0, 90, 10), 101]
    for k, value in enumerate(TEN_YEARS):
        body.append(block(edges[k], edges[k + 1], upper, str(value) if value else "–") + tick(edges[k], 150 if wide else 62))
    css = ""
    borders = [*GROUP_STARTS, 101]
    begin = lambda g: 2.6 + .42 * g  # second at which a group of the second table comes in
    for g, value in enumerate(FINE):
        s = begin(g)
        css += loop(f"b{g}", f"0%,{percent(s)}{{opacity:0}}{percent(s + .25)}{{opacity:.9}}{percent(s + 1.1)},100%{{opacity:0}}", f"{num(SECONDS)}s linear", "opacity:0;")
        body.append(block(borders[g], borders[g + 1], lower, str(value) if value else "–", f'class="motion b{g}"') + tick(borders[g], 608 if wide else 652))
        a, b = at(borders[g]), at(borders[g + 1]) - 3
        beam = (a, 236, b - a, zero - 236) if wide else (zero, a, 560 - zero, b - a)
        body.append(f'<rect x="{num(beam[0])}" y="{num(beam[1])}" width="{num(beam[2])}" height="{num(beam[3])}" fill="url(#beam)" class="motion b{g}"/>')
        if wide:  # sums of the group below its published number
            css += loop(f"o{g}", f"0%,{percent(s + .3)}{{opacity:1}}{percent(s + .8)},94%{{opacity:0}}100%{{opacity:1}}", f"{num(SECONDS)}s linear", "opacity:0;")
            css += loop(f"n{g}", f"0%,{percent(s + .3)}{{opacity:0}}{percent(s + .8)},94%{{opacity:1}}100%{{opacity:0}}", f"{num(SECONDS)}s linear")
            for name, total in zip("on", sums):
                body.append(f'<g class="{name}{g}{" motion" if name == "o" else ""}">' + text(f"{total[g]:.1f}", (a + b) / 2, 570, 22, kit.RESTORED, 500, "middle") + "</g>")

    def bars(values: np.ndarray, ages: range) -> str:
        out = ""
        for age in ages:
            tall = values[age] * unit
            if tall >= .6:
                out += f"M{num(at(age) + step / 2)} {zero}v{num(-tall)}" if wide else f"M{zero} {num(at(age) + step / 2)}h{num(tall)}"
        return out

    # The single ages between two borders of the tables keep their proportions, so that one factor moves them all.
    atoms = [*_ATOMS, 101]
    for i in range(16):
        ages = range(atoms[i], atoms[i + 1])
        ratio = first[ages.start] / new[ages.start] if new[ages.start] > 0 else 1
        s = begin(group[ages.start]) + .2
        scale = (lambda f: f"scaleY({num(f, 3)})") if wide else (lambda f: f"scaleX({num(f, 3)})")
        css += loop(f"m{i}", f"0%,{percent(s)}{{transform:{scale(ratio)};animation-timing-function:cubic-bezier(.3,1.6,.5,1)}}{percent(s + .8)},94%{{transform:none}}100%{{transform:{scale(ratio)}}}",
                    f"{num(SECONDS)}s linear", f"transform-origin:0 {zero}px;" if wide else f"transform-origin:{zero}px 0;")
        d = bars(new, ages)
        if d:
            body.append(f'<path class="m{i}" d="{d}" fill="none" stroke="{kit.RESTORED}" stroke-width="{num(step * .68)}"/>')
    # Outline of the first estimate.
    edge = "".join((f"{'L' if age else 'M'}{num(at(age))} {num(zero - first[age] * unit)}H{num(at(age + 1))}" if wide else
                    f"{'L' if age else 'M'}{num(zero + first[age] * unit)} {num(at(age))}V{num(at(age + 1))}") for age in range(101))
    css += loop("g", f"0%,{percent(2.6)}{{opacity:0}}{percent(3.2)},94%{{opacity:.85}}100%{{opacity:0}}", f"{num(SECONDS)}s linear", "opacity:.85;")
    body.append(f'<path class="g" d="{edge}" fill="none" stroke="{kit.TEXT}" stroke-width="1.8" stroke-dasharray="5 5"/>')
    body.append(f'<path stroke="{kit.MUTED}" stroke-width="2" d="{f"M{start - 6} {zero}H{num(at(101) + 3)}" if wide else f"M{zero} {start - 6}V{num(at(101) + 3)}"}"/>')
    if wide:
        body += [text("Ten-year groups", at(101), 150, 23, kit.PUBLISHED, 500, "end"), text("Second table", at(101), 608, 23, kit.PUBLISHED, 500, "end"),
                 text("Dashed: ages from the ten-year groups alone", at(101), 262, 23, kit.MUTED, anchor="end")]
    else:
        body += [text("Dashed: ages from", 548, 1000, 22, kit.MUTED, anchor="end"), text("the ten-year groups", 548, 1028, 22, kit.MUTED, anchor="end")]

    # The gain in the whole country.
    y = 646 if wide else 1064
    rows = data["mean_age"]["groups"]
    high = 178 if wide else 330
    body += [box(0, y, width, high, kit.PANEL, 0), text("Error of the mean age in Germany", 36, y + 46, 28, kit.TEXT, 500)]
    if wide:
        body.append(text("By residents of the cell, against the published mean age", width - 36, y + 45, 24, kit.MUTED, anchor="end"))
    for i, (words, _, before, after) in enumerate(rows):
        x, top = (36 + i * 247, y + 98) if wide else ((36 + (i - 1) % 2 * 340, y + 178 + (i - 1) // 2 * 88) if i else (36, y + 92))
        if wide and i:
            body.append(f'<path stroke="{kit.LINE}" stroke-width="2" d="M{x - 24} {top - 28}v80"/>')
        change = f"−{100 * (1 - after / before):.1f}%"
        words = f"{words} residents" if i and not wide else words
        body.append(text(change, x, top, 34, kit.RESTORED if i else kit.GREEN, 500) + text(words, x + kit.text_width(change, 34, 500) + 14, top - 1, 23 if wide else 24, kit.TEXT)
                    + text(f"{before:.2f} to {after:.2f} years", x, top + 38, 24, kit.MUTED))
    way = 'x1="0" y1="1" x2="0" y2="0"' if wide else 'x1="1" x2="0"'  # from the second table to the bars
    defs = (f'<linearGradient id="beam" {way}>'
            f'<stop offset="0" stop-color="{kit.PUBLISHED}" stop-opacity=".5"/><stop offset="1" stop-color="{kit.PUBLISHED}" stop-opacity="0"/></linearGradient>')
    description = (f"Ages 0 to 100 of an invented cell with {sum(TEN_YEARS)} residents. The ten-year groups alone put {sums[0][0]:.1f} of the 13 children under 10 below the age of 3. "
                   f"The second table publishes 8 children under 3 and raises the estimate to {sums[1][0]:.1f}. In Germany, the error of the mean age falls from {rows[0][2]:.2f} to {rows[0][3]:.2f} years.")
    return (document(width, y + high, "A second count of the ages", description, css, body, defs),
            {"illustration": {"ten_year_groups": list(TEN_YEARS), "second_table": list(FINE), "first_estimate": [round(float(v), 2) for v in sums[0]], "estimate": [round(float(v), 2) for v in sums[1]]},
             "cells": data["mean_age"]["cells"], "groups": rows})
