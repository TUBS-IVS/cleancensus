"""The title figure and the number strip.

Title figure: Germany seen from the south with one column per square of 10 km. Blue is the number of dwellings by floor
area that the 100 m cells of the square publish, orange the rest of the published 10 km number, which the harmonization
puts back into the cells. The height of a column grows with the square root of its dwellings, so that rural squares stay
visible next to Berlin; the two colors divide it in proportion.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from tools.readme_figures import svgkit as kit

SECONDS = 18.0
WAVE_SECONDS = 4.0
Square = tuple[int, int, int, int]  # x and y in units of 10 km, dwellings in the 10 km table and in the 100 m cells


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
    legend: tuple[float, float]

    def project(self, x: float, y: float) -> tuple[float, float, float]:
        depth = self.distance + (y - self.target[1]) * math.cos(self.elevation)
        return (self.center[0] + self.focal * (x - self.target[0]) / depth,
                self.center[1] - self.focal * (y - self.target[1]) * math.sin(self.elevation) / depth, self.focal / depth)


VIEWS = {
    kit.WIDE: View(1280, 700, (435.5, 311.5), (912, 366), 210, math.radians(41), 1900, 112, (52, 146, 100),
                   (("Harmonized census grids", "for Germany"), 316), (56, 424)),
    kit.PHONE: View(720, 1210, (435.5, 311.5), (360, 662), 210, math.radians(44), 2060, 116, (32, 122, 108),
                    (("Harmonized census grids for Germany",), 246), (36, 1034)),
}


def _millions(value: float) -> str:
    return f"{value / 1e6:.1f} million"


def hero(squares: list[Square], width: int = kit.WIDE) -> tuple[str, dict]:
    view = VIEWS[width]
    total, seen = sum(s[2] for s in squares), sum(min(s[2], s[3]) for s in squares)
    per_root = view.tallest / math.sqrt(max(s[2] for s in squares))
    rows: dict[int, list[Square]] = {}
    for square in squares:
        rows.setdefault(square[1], []).append(square)
    south, north = min(rows), max(rows)
    body = [f'<rect width="{view.width}" height="{view.height}" fill="url(#glow)"/>']
    for y in sorted(rows, reverse=True):  # from the back to the front
        _, base, pitch = view.project(0, y + 0.5)
        published = restored = ""
        for x, _, count, visible in sorted(rows[y]):
            left = view.project(x + 0.5, y + 0.5)[0]
            tall = per_root * math.sqrt(count) * pitch * view.distance / view.focal
            blue = tall * min(visible, count) / count if count else 0.0
            if blue >= 0.3:
                published += f"M{kit.num(left)} 0v{kit.num(-blue)}"
            if tall - blue >= 0.3:
                restored += f"M{kit.num(left)} {kit.num(-blue)}v{kit.num(blue - tall)}"
        delay = kit.num((y - south) / (north - south) * WAVE_SECONDS, 2)
        body.append(f'<g transform="translate(0 {kit.num(base)})" stroke-width="{kit.num(pitch * 0.55)}">'
                    f'<path stroke="url(#seen)" d="{published}"/>'
                    f'<path class="r" style="animation-delay:{delay}s" stroke="{kit.RESTORED}" d="{restored}"/></g>')
    x, y, size = view.title
    # The name of the finished grids; the year lights up with the restored dwellings.
    body.append(kit.text("CleanCensus", x, y, size, kit.TEXT, 500))
    below, year_size = (106, size) if width == kit.WIDE else (74, 66)
    body.append(kit.text("2022", x, y + below, year_size, kit.RESTORED, 300))
    claim, top = view.claim
    body.append(kit.lines(claim, x + 4, top, 38))
    body.append(_legend(view, seen, total - seen))
    css = kit.loop("r", "0%{opacity:0;transform:translateY(-70px)}5%,86%{opacity:1;transform:none}91%,100%{opacity:0;"
                        "transform:none}", f"{kit.num(SECONDS)}s cubic-bezier(.3,.7,.3,1)")
    css += kit.loop("k", "0%,4%{opacity:.12}26%,90%{opacity:1}94%,100%{opacity:.12}", f"{kit.num(SECONDS)}s linear")
    defs = (f'<linearGradient id="seen" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="{-view.tallest}">'
            '<stop offset="0" stop-color="#1d5f9e"/><stop offset=".25" stop-color="#3fb2ff"/><stop offset="1"'
            ' stop-color="#d8f0ff"/></linearGradient>'
            f'<radialGradient id="glow" gradientUnits="userSpaceOnUse" cx="{view.center[0]}" cy="{view.center[1]}" r="520">'
            '<stop offset="0" stop-color="#26336b" stop-opacity=".7"/>'
            f'<stop offset="1" stop-color="{kit.BACKGROUND}" stop-opacity="0"/></radialGradient>')
    description = (f"Map of Germany with one column per square of 10 km. The 100 m cells publish {_millions(seen)} of "
                   f"{_millions(total)} dwellings by floor area; the harmonization restores the other {_millions(total - seen)}.")
    return (kit.document(view.width, view.height, "CleanCensus 2022", description, css, body, defs),
            {"squares": len(squares), "dwellings_10km_table": total, "dwellings_published_in_100m_cells": seen,
             "dwellings_restored": total - seen})


def _legend(view: View, seen: int, restored: int) -> str:
    x, y = view.legend
    entries = [("published in the 100 m cells", seen, kit.PUBLISHED, ""),
               ("restored by the harmonization", restored, kit.RESTORED, ' class="k"')]
    step = 104 if view.width == kit.WIDE else 0
    out = ""
    for i, (words, value, color, motion) in enumerate(entries):
        left = x if step else x + i * 330
        top = y + i * step
        out += (f'<g{motion}><rect x="{left}" y="{top}" width="8" height="72" rx="4" fill="{color}"/>'
                + kit.text(_millions(value), left + 24, top + 32, 42, kit.TEXT, 500)
                + kit.text(words, left + 24, top + 67, 26 if step else 22, kit.MUTED) + "</g>")
    note = "Dwellings by floor area, one column per 10 km square"
    return out + kit.text(note, x, y + (238 if step else 128), kit.SMALL, kit.MUTED)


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
