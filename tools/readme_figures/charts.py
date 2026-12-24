"""Charts of the README and of the method document: hidden share per table, example square, corrections, weights, noise."""
from __future__ import annotations

import math

import numpy as np

from cleancensus.denoise import Noise, published_given_true
from cleancensus.harmonization import BLEND_OWN, BLEND_STD
from cleancensus.tenure import SPEC_EXPECTED
from tools.readme_figures import svgkit as kit

# topic -> (name in the figure, unit that is counted)
TOPICS = {
    "Familienstand": ("Marital status", "persons"),
    "Geburtsland": ("Country of birth", "persons"),
    "Pers_Staatsangehoerigkeit": ("German or foreign citizenship", "persons"),
    "Pers_StaatsangGruppen": ("Groups of citizenships", "persons"),
    "Pers_ZahlStaatsang": ("Number of citizenships", "persons"),
    "Pers_Religion": ("Religion", "persons"),
    "Haushaltsgroesse": ("Household size", "households"),
    "Lebensform": ("Type of household", "households"),
    "HH_Seniorenstatus": ("Households with seniors", "households"),
    "HH_Familientyp": ("Households by family type", "households"),
    "Fam_Groesse": ("Family size", "families"),
    "Fam_TypNachKindern": ("Families by age of children", "families"),
    "Geb_Gebaeudetyp": ("Buildings by type", "buildings"),
    "Geb_AnzahlWohnungen": ("Dwellings per building", "buildings"),
    "Geb_Baujahr": ("Year of construction", "buildings"),
    "Geb_Energietraeger": ("Heating fuel of buildings", "buildings"),
    "Heizungsart": ("Heating system of buildings", "buildings"),
    "Whg_Gebaeudetyp": ("Dwellings by building type", "dwellings"),
    "Whg_Heizungsart": ("Heating system of dwellings", "dwellings"),
    "Energietraeger": ("Heating fuel of dwellings", "dwellings"),
    "Raeume": ("Number of rooms", "dwellings"),
    "Wohnflaeche": ("Floor area", "dwellings"),
}


def _bar(x: float, y: float, width: float, height: float, color: str, extra: str = "") -> str:
    radius = min(4.0, width / 2, height / 2)
    return (f'<rect x="{kit.num(x)}" y="{kit.num(y)}" width="{kit.num(width)}" height="{kit.num(height)}"'
            f' rx="{kit.num(radius)}" fill="{color}"{extra}/>')


def visible(topics: dict[str, dict], width: int = kit.WIDE) -> tuple[str, dict]:
    """Share of every table that the 100 m cells publish; the bar is the missing rest."""
    wide = width == kit.WIDE
    share = {name: 100 * t["100m"] / t["10km"] for name, t in topics.items()}
    order = sorted(share, key=share.get)
    row, top = (36, 158) if wide else (62, 206)
    left, right = (560, 1120) if wide else (40, 566)
    low = 80.0
    height = top + row * len(order) + 28

    def at(value):
        return left + (value - low) / (100 - low) * (right - left)

    body = []
    for tick in range(int(low), 101, 5):
        x = kit.num(at(tick))
        body.append(f'<path stroke="{kit.LINE}" stroke-width="{2 if tick == 100 else 1}" d="M{x} {top - 24}V{height - 28}"/>'
                    + kit.text(f"{tick} %", at(tick), top - 36, kit.SMALL, kit.MUTED, anchor="middle"))
    for i, name in enumerate(order):
        middle, (words, unit) = top + row * i + row / 2, TOPICS[name]
        line = middle if wide else middle + 14
        x = at(share[name])
        body.append(kit.text(words, 40, middle + 8, 25) if wide else kit.text(words, left, middle - 8, 25))
        body.append(f'<g class="g" style="transform-origin:{kit.num(at(100))}px 0;animation-delay:{kit.num(i * 0.09, 2)}s">'
                    + _bar(x, line - 6, max(at(100) - x, 1), 12, kit.RESTORED) + "</g>")
        body.append(f'<circle cx="{kit.num(x)}" cy="{kit.num(line)}" r="7" fill="{kit.PUBLISHED}" stroke="{kit.BACKGROUND}"'
                    ' stroke-width="2"/>')
        body.append(kit.text(f"{share[name]:.1f} %", width - 40, line + 8, 25, kit.TEXT, 500, "end"))
        if not wide:
            body.append(kit.text(unit, at(100), middle - 8, 22, kit.MUTED, anchor="end"))
        else:
            body.append(kit.text(unit, left - 24, middle + 8, 22, kit.MUTED, anchor="end"))
    x, y = 40, 54
    for words, mark in (("published in the 100 m cells", f'<circle cx="{x + 11}" cy="{y - 9}" r="8" fill="{kit.PUBLISHED}"/>'),
                        ("missing there", None)):
        body.append((mark or _bar(x, y - 15, 30, 12, kit.RESTORED)) + kit.text(words, x + (28 if mark else 42), y, 26))
        x, y = (x + 28 + kit.text_width(words, 26) + 52, y) if wide else (x, y + 44)
    css = kit.loop("g", "0%{transform:scaleX(0)}12%,92%{transform:none}100%{transform:scaleX(0)}",
                   "16s cubic-bezier(.3,.7,.3,1)")
    least, most = order[0], order[-1]
    description = (f"Share of each of the {len(order)} census tables that the 100 m cells publish, relative to the 10 km table: "
                   f"from {share[least]:.1f} % ({TOPICS[least][0].lower()}) to {share[most]:.1f} % ({TOPICS[most][0].lower()}).")
    return (kit.document(width, height, "Published share of the census tables", description, css, body),
            {name: round(share[name], 2) for name in order})


def square(example: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """One square kilometer cell by cell: published numbers on the left, harmonized numbers on the right."""
    wide = width == kit.WIDE
    cell = 46 if wide else 60
    side = 10 * cell
    corners = [(80, 98), (width - 80 - side, 98)] if wide else [(60, 98), (60, 98 + side + 266)]
    height = corners[1][1] + side + 164
    most = max(v for key in ("cells_published", "cells_harmonized") for r in example[key] for v in r if v)
    body = []
    sums = {}
    for (x0, y0), key, words in zip(corners, ("cells_published", "cells_harmonized"),
                                    ("Published cells", "Harmonized cells")):
        numbers = example[key]
        sums[key] = sum(v for row in numbers for v in row if v)
        body.append(kit.text(words, x0, y0 - 26, 34, kit.TEXT, 500))
        for r, row in enumerate(numbers):
            for c, value in enumerate(row):
                x, y = x0 + c * cell, y0 + r * cell
                shown = value is not None and value >= 0.05
                new = shown and key == "cells_harmonized" and not example["cells_published"][r][c]
                fill = kit.PANEL if not shown else kit.RESTORED if new else kit.PUBLISHED
                strength = 1 if not shown else 0.5 + 0.5 * math.sqrt(value / most)
                tile = (f'<rect x="{x + 1.5}" y="{y + 1.5}" width="{cell - 3}" height="{cell - 3}" rx="6" fill="{fill}"'
                        f' fill-opacity="{kit.num(strength, 2)}"/>')
                if shown:
                    digits = f"{value:.0f}" if value == round(value) else f"{value:.1f}"
                    tile += kit.text(digits, x + cell / 2, y + cell / 2 + 7, 20 if wide else 25, kit.BACKGROUND, 500, "middle")
                delay = f' class="n" style="animation-delay:{kit.num((r + c) * 0.12, 2)}s"' if new else ""
                body.append(f"<g{delay}>{tile}</g>" if delay else tile)
        published = key == "cells_published"
        rows = [("Sum of the cells", sums[key]), ("Published square", example["square_published"]) if published else
                ("Square adjusted to the 10 km table", example["square_harmonized"])]
        for i, (words, value) in enumerate(rows):
            line = y0 + side + 46 + i * 40
            body.append(kit.text(words, x0, line, 26, kit.MUTED)
                        + kit.text(f"{value:.{0 if published else 1}f}", x0 + side, line, kit.LABEL, kit.TEXT, 500, "end"))
        body.append(kit.text("1 and 2 are never published" if published else "Values of the cells are estimates",
                             x0, y0 + side + 132, kit.SMALL, kit.MUTED))
    if wide:
        x, y = width / 2, 98 + side / 2
        body.append(f'<path fill="none" stroke="{kit.MUTED}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"'
                    f' d="M{x - 34} {y}h68m-20 -20l20 20l-20 20"/>')
    css = kit.loop("n", "0%,6%{opacity:0;transform:translateY(-18px)}12%,90%{opacity:1;transform:none}96%,100%{opacity:0;"
                        "transform:none}", "14s ease-out")
    description = (f"Buildings with 3 to 6 dwellings in one square kilometer of Braunschweig. The published 100 m cells add up to "
                   f"{sums['cells_published']:.0f}, the published number of the square is {example['square_published']:.0f}. "
                   f"The harmonized cells add up to {sums['cells_harmonized']:.0f}, the adjusted number of the square.")
    return (kit.document(width, height, "Example square", description, css, body),
            {"sum_published_cells": sums["cells_published"], "square_published": example["square_published"],
             "sum_harmonized_cells": round(sums["cells_harmonized"], 3), "square_harmonized": example["square_harmonized"]})


def corrections(entries: list[dict], width: int = kit.WIDE) -> tuple[str, dict]:
    """Small multiples, one scale each: value of the former version, of the current version and of the census."""
    wide = width == kit.WIDE
    columns = 3 if wide else 1
    pad, gap = 44, 52
    room = (width - 2 * pad - (columns - 1) * gap) / columns
    titles = [kit.wrap(entry["title"], 28, room, 500) for entry in entries]
    first_bar = 56 + max(map(len, titles)) * 36
    block, rows = first_bar + 134, -(-len(entries) // columns)
    height = rows * block + 80
    body, css = [], ""
    for i, entry in enumerate(entries):
        x, y = pad + i % columns * (room + gap), 24 + i // columns * block
        target = entry.get("published")
        top = max(entry["before"], entry["now"], target or 0) * 1.02
        reach = room - 118
        body.append(kit.lines(titles[i], x, y + 40, 28, kit.TEXT, 500))
        first = y + first_bar
        for k, (value, color) in enumerate(((entry["before"], "#5a6896"), (entry["now"], kit.RESTORED))):
            line = first + k * 48
            long = value / top * reach
            bar = _bar(x, line, long, 28, color)
            if k:
                css += (f"@keyframes c{i}{{0%,8%{{transform:scaleX({kit.num(entry['before'] / value, 3)})}}24%,92%{{transform:none}}"
                        f"100%{{transform:scaleX({kit.num(entry['before'] / value, 3)})}}}}"
                        f".c{i}{{transform-origin:{kit.num(x)}px 0;animation:c{i} 12s ease-in-out infinite both}}")
                bar = f'<g class="c{i}">{bar}</g>'
            body.append(bar + kit.text(entry["format"].format(value), x + room, line + 23, 29, kit.TEXT, 500, "end"))
        if target:
            at = x + target / top * reach
            body.append(f'<path stroke="{kit.PUBLISHED}" stroke-width="4" stroke-linecap="round"'
                        f' d="M{kit.num(at)} {first - 8}v{28 + 48 + 16}"/>')
    at, line = float(pad), height - 34
    for words, color in (("previous version", "#5a6896"), ("this version", kit.RESTORED), ("published", kit.PUBLISHED)):
        body.append(_bar(at, line - 18, 22, 20, color) if color != kit.PUBLISHED else
                    f'<path stroke="{color}" stroke-width="4" stroke-linecap="round" d="M{kit.num(at + 11)} {line - 20}v24"/>')
        body.append(kit.text(words, at + 34, line, 25, kit.MUTED))
        at += 34 + kit.text_width(words, 25) + 40
    description = "; ".join(f"{e['title']}: {e['format'].format(e['before'])} before, {e['format'].format(e['now'])} now"
                            + (f", {e['format'].format(e['published'])} published" if e.get("published") else "") for e in entries)
    return (kit.document(width, height, "Effect of the corrections", description, css, body),
            {e["title"]: {k: e[k] for k in ("before", "now", "published") if k in e} for e in entries})


def trust(width: int = kit.WIDE) -> tuple[str, dict]:
    """Weight of a cell's own numbers against the pattern of its square, computed with the blends of the package."""
    wide = width == kit.WIDE
    left, right, top, bottom = (120, width - 330, 92, 520) if wide else (96, width - 40, 92, 540)
    words = kit.wrap("Persons, households, dwellings or buildings of the cell per category", 25, right - left)
    height = bottom + (68 + 33 * len(words) if wide else 262)
    most = 10.0

    def place(cases, weight):
        return left + cases / most * (right - left), bottom - weight * (bottom - top)

    def curve(blend, classes):
        cases = np.array(sorted({0.0, most, *(c for c in (blend.t_pc,) if c < most)}))
        return [place(c, w) for c, w in zip(cases, blend.weights(cases * classes, classes))]

    def path(points):
        return "M" + "L".join(f"{kit.num(x)} {kit.num(y)}" for x, y in points)

    standard = curve(BLEND_STD, 6)
    body = [f'<path fill="url(#own)" d="{path(standard)}V{bottom}H{left}z"/>',
            f'<path fill="{kit.VIOLET}" fill-opacity=".16" d="{path(standard)}V{top}H{left}z"/>']
    for tick in (0, 0.25, 0.5, 0.75, 1):
        y = place(0, tick)[1]
        body.append(f'<path stroke="{kit.LINE}" d="M{left} {kit.num(y)}H{right}"/>'
                    + kit.text(f"{100 * tick:.0f} %", left - 14, y + 8, kit.SMALL, kit.MUTED, anchor="end"))
    for tick in range(0, int(most) + 1, 2):
        body.append(kit.text(str(tick), place(tick, 0)[0], bottom + 34, kit.SMALL, kit.MUTED, anchor="middle"))
    body.append(kit.lines(words, (left + right) / 2, bottom + 74, 25, kit.MUTED, anchor="middle"))
    if SPEC_EXPECTED.blend != BLEND_OWN:  # the figure draws one curve for both groups
        raise ValueError(f"owners and renters weigh {SPEC_EXPECTED.blend}, dwellings and buildings by type "
                         f"{BLEND_OWN}: draw one curve for each")
    series = [("Standard", standard, kit.PUBLISHED),
              ("Dwellings and buildings by type, owners and renters", curve(BLEND_OWN, 10), kit.RESTORED)]
    for i, (name, points, color) in enumerate(series):
        body.append(f'<path fill="none" stroke="{color}" stroke-width="5" stroke-linejoin="round" d="{path(points)}"/>')
        if wide:
            x, y = right + 34, top + 34 + i * 92
        else:
            x, y = left, bottom + 142 + i * 42
        body.append(_bar(x, y - 9, 30, 6, color) + kit.lines(kit.wrap(name, 26, 230 if wide else 560), x + 44, y, 26))
    body.append(kit.text("Weight of the numbers of the cell", left, 46, 26, kit.MUTED))
    x, y = place(5.6, 0.36)
    body.append(kit.text("numbers of the cell", x, y, 28, kit.TEXT, 500, "middle"))
    x, y = place(0.15, 0.905)
    body.append(kit.text("pattern of the square", x, y, 26 if wide else 24, kit.TEXT, 500))
    (x0, y0), (x1, y1), (x2, _) = standard
    css = kit.loop("p", f"0%{{transform:translate({kit.num(x0)}px,{kit.num(y0)}px)}}45%{{transform:translate({kit.num(x1)}px,"
                        f"{kit.num(y1)}px)}}90%,100%{{transform:translate({kit.num(x2)}px,{kit.num(y1)}px)}}", "9s linear")
    body.append(f'<g class="p motion"><circle r="16" fill="#fff" fill-opacity=".25"/><circle r="8" fill="#fff"/></g>')
    defs = (f'<linearGradient id="own" x2="0" y2="1"><stop offset="0" stop-color="{kit.PUBLISHED}" stop-opacity=".42"/>'
            f'<stop offset="1" stop-color="{kit.PUBLISHED}" stop-opacity=".08"/></linearGradient>')
    low, cases = BLEND_STD.w_min, BLEND_STD.t_pc
    description = (f"Weight of the published numbers of a cell against the pattern of its square. In the standard case it rises from "
                   f"{low:.0%} in an empty cell to 100 % from {cases:.0f} cases per category on. It is {BLEND_OWN.w_min:.1%} for "
                   "dwellings and buildings by type and for owners and renters.").replace("%", " %").replace("  ", " ")
    return (kit.document(width, height, "Weight of the numbers of a cell", description, css, body, defs),
            {"standard": [low, cases, BLEND_STD.w_max], "own": [BLEND_OWN.w_min],
             "owners_and_renters": [SPEC_EXPECTED.blend.w_min]})


def noise(width: int = kit.WIDE) -> tuple[str, dict]:
    """Probability of every published number for the true numbers 0 to 8, from the noise model of the denoising."""
    wide = width == kit.WIDE
    true, published = range(9), range(13)
    table = published_given_true(Noise(gauss_from=len(published)))
    left, top = (236, 40) if wide else (92, 76)
    dx, dy = (108, 46) if wide else (66, 48)
    height = top + dy * len(published) + (92 if wide else 100)
    bottom = top + dy * len(published)
    body = []

    def center(t, p):
        return left + (t + 0.5) * dx, bottom - (p + 0.5) * dy

    span = dx * len(true)
    body.append(f'<rect x="{left}" y="{bottom - 3 * dy}" width="{span}" height="{2 * dy}" rx="8" fill="{kit.PANEL}"/>'
                + kit.text("1 and 2 are never published", left + span - 20, bottom - 2 * dy + 8, kit.SMALL, kit.MUTED, anchor="end"))
    for t in true:
        body.append(kit.text(str(t), center(t, 0)[0], bottom + 34, 26, kit.TEXT, 500, "middle"))
        column = ""
        for p in published:
            chance = table[p, t]
            if chance > 0.002:
                x, y = center(t, p)
                r = math.sqrt(chance) * dy * 0.62
                column += f'<circle cx="{kit.num(x)}" cy="{kit.num(y)}" r="{kit.num(r)}" fill="{kit.PUBLISHED}"/>'
                if chance >= 0.5:
                    column += kit.text(f"{100 * chance:.0f} %", x, y + 7, 19, kit.BACKGROUND, 500, "middle")
                elif chance >= 0.3 and wide:
                    column += kit.text(f"{100 * chance:.0f} %", x + r + 6, y + 7, 19, kit.MUTED)
        body.append(f'<g class="t" style="animation-delay:{kit.num(t * 0.35, 2)}s">{column}</g>')
    for p in published:
        body.append(kit.text(str(p), left - 18, center(0, p)[1] + 9, 26, kit.MUTED if p in (1, 2) else kit.TEXT, 500, "end"))
    body.append(kit.text("True number of a cell", left + span / 2, bottom + 74, 26, kit.MUTED, anchor="middle"))
    if wide:
        body.append(kit.lines(("Published", "number"), 44, top + 32, 26, kit.MUTED))
    else:
        body.append(kit.text("Published number", 34, 42, 26, kit.MUTED))
    css = kit.loop("t", "0%{opacity:0;transform:translateY(-20px)}6%,90%{opacity:1;transform:none}97%,100%{opacity:0;transform:none}",
                   "14s ease-out")
    description = ("Probability of each published number for the true numbers 0 to 8. A true 1 is published as 0 with "
                   f"{table[0, 1]:.0%} and as 3 with {table[3, 1]:.0%}; 1 and 2 are never published.").replace("%", " %")
    return (kit.document(width, height, "Noise model of the published counts", description, css, body),
            {f"true_{t}": {str(p): round(float(table[p, t]), 4) for p in published if table[p, t] > 0} for t in true})
