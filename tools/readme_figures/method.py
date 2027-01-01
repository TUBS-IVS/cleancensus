"""The whole method on one page: a square kilometer on its way through five parts, with the main rules next to it."""
from __future__ import annotations

from dataclasses import dataclass

from cleancensus.denoise import AVERAGE_FIELDS, COUNT_FIELDS, SIZE_CLASS_EDGES, TARGETS
from cleancensus.fine_ages import GROUP_STARTS
from tools.readme_figures import svgkit as kit
from tools.readme_figures.stack import ARRIVAL, COLORS, SECONDS, SHADES, WHITE, late, stack
from tools.readme_figures.svgkit import box, lock, loop, num, path, point, text

TITLE = "From published tables to clean cells"
INPUTS, BALANCED = len(COUNT_FIELDS) + len(AVERAGE_FIELDS), 7  # numbers of a cell in the regression, tables of the last step
SUBTITLE = ("Illustration  /  One square kilometer", "on its way through the method")
LEGEND = (("Published", "b"), ("Estimated", "o"), ("Corrected by regression", "v"), ("Homes and dormitories", "w"), ("Stays fixed", ""))


@dataclass(frozen=True)
class Rule:
    title: str
    sentence: str
    fixed: str | None = None  # what the step leaves unchanged
    color: str | None = None  # of its marker; the color of the part without one


@dataclass(frozen=True)
class Part:
    title: str
    note: str
    rules: tuple[Rule, ...]


PARTS = (
    Part("Published tables", "census of 15 May 2022", (
        Rule("Squares of 10 and 1 km", "The most complete tables. They set the sums for all cells."),
        Rule("Cells of 100 m", "Small numbers are left out, many others are shifted a little."))),
    Part("Correct the census noise", "by regression", (
        Rule(f"{INPUTS} numbers per cell", "All tables of a cell describe the same people."),
        Rule("Neighborhood", "The squares around a cell show what to expect."),
        Rule(f"{len(TARGETS) * len(SIZE_CLASS_EDGES)} regressions", f"One for each of {len(TARGETS)} numbers and {len(SIZE_CLASS_EDGES)} sizes of cells."),
        Rule("Prediction and census", "The more reliable of the two counts more."))),
    Part("Estimate what is hidden", "before the fit", (
        Rule("Small cells", "Residents tell how many households are missing."),
        Rule("Household types", "What one household table leaves out, another one shows."),
        Rule("Buildings by type", "Dwellings reveal the buildings that the census leaves out."),
        Rule("Owners and renters", "A rate of 0 or 100 % can hide a few households."),
        Rule("Vacant dwellings", "Without a rate, dwellings are compared with households."),
        Rule("Homes and dormitories", "Residents beyond the households of a cell live there.", color=WHITE))),
    Part("Fit from coarse to fine", "10 km, then 1 km, then 100 m", (
        Rule("Iterative fitting (IPF)", "Cells and sums are scaled in turn until both agree."),
        Rule("Weight by size", "In most tables, the numbers of larger cells count more."),
        Rule("Single ages", "The age groups of the census become the ages 0 to 100."),
        Rule("Men and women", "Every age is divided as in the municipality."),
        Rule("Country of birth", "Germany and abroad first, then the groups abroad."),
        Rule("Shared groups", "Tables that count singles or couples share one number."))),
    Part("Fine-tune and check", "in this order", (
        Rule("Second count", f"Another table with {len(GROUP_STARTS)} age groups corrects the ages.", "Residents of a cell"),
        Rule("Household mix", "Cells trade household sizes to fit their residents better.", "Residents and households"),
        Rule("Category balance", f"In {BALANCED} tables, surplus moves between categories of a cell.", "Total of each cell"),
        Rule("Checks", "Sums and gaps. The mean age, used in no step, judges the result."))))


@dataclass(frozen=True)
class Layout:
    """Places in the drawing area. ``columns`` of rules stand ``step`` apart, ``indent`` from the line that holds a part together."""

    size: float  # half the width of a cell
    center: float  # of the grids
    coarse: tuple[float, float]  # square of 10 km: height and half the width of its squares
    line: float
    indent: float
    columns: int
    step: float
    width: float  # of a rule
    title: float  # type sizes of a rule
    text: float
    lead: float  # from the heading to the first rule
    gap: float  # from the last line of a rule to the next title
    part: float  # from the last line of a part to the next heading
    top: float  # the first heading
    lower: tuple[float, ...]  # how far the grids stand below the middle of their text
    sums: tuple[str, ...]


LAYOUTS = {
    kit.WIDE: Layout(19.8, 240, (106, 11), 504, 28, 2, 364, 350, 26.5, 21.5, 54, 43, 82, 222, (62, 124, 64, 62, 40), ("sums of the square",)),
    kit.PHONE: Layout(10.4, 126, (250, 6), 258, 0, 1, 0, 434, 30, 25.5, 88, 46, 88, 240, (82, 30, 30, 50, 30), ("sums of", "the square"))}


def _rule(rule: Rule, k: int, x: float, y: float, layout: Layout, delay: float) -> tuple[str, float]:
    """Marker, title and sentence, and how far the last line lies below the title."""
    title, size, mark, indent = layout.title, layout.text, rule.color or COLORS[k], layout.title * 1.13
    words = kit.wrap(rule.sentence, size, layout.width - indent)
    if kit.text_width(rule.title, title, 500) > layout.width - indent:
        raise ValueError(f"no room for {rule.title!r}")
    dot = x + 7 if layout.indent else x
    body = (point(dot, y - title * .34, 17, mark, f'class="glow motion"{late(delay)}') + point(dot, y - title * .34, 7, mark)
            + text(rule.title, x + indent, y, title, kit.TEXT, 500)
            + kit.lines(words, x + indent, y + size * 1.36, size, kit.MUTED, spacing=1.28))
    high = size * (1.36 + (len(words) - 1) * 1.28)
    if rule.fixed:
        high += size * 1.45
        body += lock(num(x + indent + 9), num(y + high - size * .28), kit.GREEN) + text(rule.fixed, x + indent + 27, y + high, size, kit.GREEN, 500)
    return body, high


def _rules(k: int, y: float, layout: Layout) -> tuple[str, float]:
    """The rules of a part from ``y`` on. Returns the drawing and the last line."""
    body, last, rules = "", y, PARTS[k].rules
    for first in range(0, len(rules), layout.columns):
        drawn = [_rule(rule, k, layout.line + layout.indent + c * layout.step, y, layout, ARRIVAL[k] + .3 + (first + c) * .4)
                 for c, rule in enumerate(rules[first:first + layout.columns])]
        body += "".join(drawing for drawing, _ in drawn)
        last = y + max(high for _, high in drawn)
        y = last + layout.gap
    return body, last


def _line(d: str, k: int) -> str:
    """A line in the color of the part, with light that runs along it."""
    return path(d, COLORS[k], 2.4, 'stroke-opacity=".38"') + path(d, COLORS[k], 4, f'pathLength="100" class="run motion"{late(ARRIVAL[k])}')


def _heading(k: int, y: float, center: float, last: float, layout: Layout, wide: bool) -> str:
    """Number, title and note of a part, and the line from its grid to its rules."""
    part, color, x, edge, middle = PARTS[k], COLORS[k], layout.line, layout.center + 10 * layout.size, y - 10
    out = (_line(f"M{num(edge)} {num(center)}H{num(x)}V{num(middle)}", k) + _line(f"M{num(x)} {num(center)}V{num(max(last, center))}", k)
           + point(edge, center, 5, color) + point(x, middle, 34, color, f'class="glow motion"{late(ARRIVAL[k] + .2)}') + point(x, middle, 21, color)
           + text(str(k + 1), x, y - 1.5, 25, kit.BACKGROUND, 500, "middle") + text(part.title, x + 36, y, 33, kit.TEXT, 500))
    return out + (text(part.note, 1244, y, 22, kit.MUTED, anchor="end") if wide else text(part.note, x + 36, y + 34, 24, COLORS[k]))


def _legend(x: float, y: float, size: float, columns: tuple[float, ...] = ()) -> str:
    """Colors of the cells in one line, or in ``columns`` at the given places."""
    out, at = "", x
    for n, (words, mark) in enumerate(LEGEND):
        row = y
        if columns:
            at, row = columns[n % len(columns)], y + n // len(columns) * size * 1.8
        out += box(at, row - 18, 20, 20, SHADES[mark], 4) if mark else lock(num(at + 10), num(row - 6), kit.GREEN)
        out += text(words, at + 32, row, size)
        at += 72 + kit.text_width(words, size)
    return out


def method(cell: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """``cell`` is the example of the figure ``regression``."""
    if len(cell["deviations"]) != INPUTS:
        raise ValueError("the example of the regression has other numbers than the code")
    wide, layout = width == kit.WIDE, LAYOUTS[width]
    heads, lasts, blocks, y = [], [], [], layout.top
    for k in range(len(PARTS)):
        drawn, last = _rules(k, y + layout.lead, layout)
        heads.append(y)
        lasts.append(last)
        blocks.append(drawn)
        y = last + layout.part
    centers = [(head + last) / 2 + lower for head, last, lower in zip(heads, lasts, layout.lower)]
    bottom, bar = lasts[-1] + 44, 76 if wide else 174
    css, defs, drawing = stack(layout.size, layout.center, layout.coarse, centers, cell["deviations"], list(layout.sums))
    css += loop("glow", "0%,100%{opacity:0}2.5%{opacity:.5}11%{opacity:0}", f"{num(SECONDS)}s ease-out")
    css += loop("run", "0%{stroke-dashoffset:100;opacity:1}9%{stroke-dashoffset:0;opacity:1}14%,100%{stroke-dashoffset:-100;opacity:0}",
                f"{num(SECONDS)}s ease-in-out", "stroke-dasharray:100 100;")
    body = [drawing, *(_heading(k, heads[k], centers[k], lasts[k], layout, wide) + blocks[k] for k in range(len(PARTS))),
            text(TITLE, 484 if wide else 36, 76, 41 if wide else 40, kit.TEXT, 500),
            kit.lines([" ".join(SUBTITLE)] if wide else SUBTITLE, 484 if wide else 36, 118, 24 if wide else 25, kit.MUTED),
            f'<rect y="{num(bottom)}" width="{width}" height="{bar}" fill="{kit.PANEL}"/>',
            _legend(44, bottom + 47, 24) if wide else _legend(36, bottom + 47, 25, (36, 372))]
    description = "A square kilometer passes five parts. " + " ".join(
        f"{k}. {part.title}: {', '.join(rule.title for rule in part.rules)}." for k, part in enumerate(PARTS, 1))
    return (kit.document(width, bottom + bar, TITLE, description, css, body, defs),
            {"parts": len(PARTS), "rules": sum(len(part.rules) for part in PARTS), "numbers_per_cell": INPUTS, "estimated_numbers": len(TARGETS),
             "sizes_of_cells": len(SIZE_CLASS_EDGES), "age_groups": len(GROUP_STARTS), "balanced_tables": BALANCED})
