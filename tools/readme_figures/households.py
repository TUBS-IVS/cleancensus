"""Figures on the number of households with denoising: its effect per class of cells, and the estimate of a single cell."""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from cleancensus.denoise import (
    _HOUSEHOLDS_ERROR,
    _HOUSEHOLDS_GAUSS_FROM,
    Noise,
    applied_variance,
    combine,
    published_given_true,
)
from tools.readme_figures import svgkit as kit

BEFORE = "#5a6896"  # previous version, as in the figure of the corrections
DOT = 10_000  # households per moving dot


def household_bound(width: int) -> tuple[str, dict]:
    """Count the residents of the known households in a fictional 100 m cell."""
    sizes = [2, 2, 2, 3, 3, 3]
    population = 14
    minimum = sum(sizes)
    step = (width - 100) / minimum
    pitch = (width - 64) / len(sizes)
    radius = min(16, pitch / 8)
    title = "How many people do the known households need?"
    desc = "Three pairs and three groups of three already need 15 people. The cell lists 14 residents."
    body = [kit.text("One example cell", 32, 49, 30, kit.TEXT, 500),
            kit.text("100 m", width - 32, 49, 26, kit.MUTED, anchor="end")]
    style = ""
    index = 0
    for k, size in enumerate(sizes):
        middle = 32 + (k + .5) * pitch
        body.append(f'<rect x="{kit.num(middle - pitch / 2 + 5)}" y="82" width="{kit.num(pitch - 10)}"'
                    f' height="80" rx="14" fill="{kit.PANEL}" stroke="{kit.LINE}" stroke-width="2"/>')
        for j in range(size):
            x = middle + (j - (size - 1) / 2) * radius * 2.25
            end = 50 + (index + .5) * step
            color = kit.PUBLISHED if index < population else kit.PINK
            body.append(f'<circle cx="{kit.num(x)}" cy="122" r="{kit.num(radius)}" fill="{kit.PUBLISHED}"/>')
            # The destination stays visible with motion disabled and between cycles.
            body.append(f'<circle cx="{kit.num(end)}" cy="269" r="{kit.num(radius)}" fill="{color}"/>')
            start = 6 + 2 * index
            style += kit.loop(f"person{index}",
                              f"0%,{start}%{{transform:translate({kit.num(x - end)}px,-147px);opacity:0}}"
                              f"{start + 2}%{{opacity:1}}{start + 18}%,86%{{transform:none;opacity:1}}"
                              "95%,100%{opacity:0}", "6s ease-in-out")
            body.append(f'<g class="motion person{index}"><circle cx="{kit.num(end)}" cy="269"'
                        f' r="{kit.num(radius)}" fill="{color}" stroke="{kit.TEXT}" stroke-width="3"/></g>')
            index += 1
    boundary = 50 + population * step
    body.extend([kit.text("3 households of 2", 32 + pitch * 1.5, 202, 26, kit.MUTED, 500, "middle"),
                 kit.text("3 households of 3", 32 + pitch * 4.5, 202, 26, kit.MUTED, 500, "middle"),
                 f'<path d="M50 302H{kit.num(boundary)}" stroke="{kit.PUBLISHED}" stroke-width="4"/>',
                 kit.text(f"{population} residents listed", 50, 349, 27, kit.PUBLISHED, 500),
                 kit.text(f"At least {minimum} needed", width - 50, 349, 27, kit.PINK, 500, "end")])
    return kit.document(width, 383, title, desc, style, body), {
        "illustrative_household_sizes": sizes, "residents": population, "minimum": minimum}


def _signed(value: float, digits: int) -> str:
    return f"{value:+.{digits}f}".replace("-", "−") if round(value, digits) else "0"


def _column(x: float, zero: float, width: float, rise: float, color: str, extra: str = "") -> str:
    """Bar from the zero line up (positive ``rise``) or down, rounded at its end only."""
    r, up = min(5.0, abs(rise)), 1 if rise > 0 else -1
    n = kit.num
    return (f'<path fill="{color}"{extra} d="M{n(x)} {n(zero)}v{n(-up * (abs(rise) - r))}q0 {n(-up * r)} {n(r)} {n(-up * r)}'
            f'h{n(width - 2 * r)}q{n(r)} 0 {n(r)} {n(up * r)}v{n(up * (abs(rise) - r))}z"/>')


def _moves(before: list[float], now: list[float]) -> list[tuple[int, int]]:
    """Classes that lose and gain a dot. The numbers per class are the measured ones, the pairs are only drawn that way."""
    change = np.cumsum(np.array(now) - np.array(before)) / DOT
    steps = np.diff(np.concatenate(([0], np.round(change).astype(int))))
    loses = [k for k, n in enumerate(steps) for _ in range(-n)]
    gains = [k for k, n in enumerate(steps) for _ in range(n)]
    return list(zip(loses, reversed(gains)))


def small_cells(table: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """Households per cell minus the expected number, by the published number of the cell: previous and this version."""
    wide = width == kit.WIDE
    classes, cells = list(table["cells"]), np.array(list(table["cells"].values()), dtype=float)
    before, now = (np.array([table[name][c] for c in classes]) for name in ("before", "now"))
    wrong = {name: float(np.abs(value * cells).sum() / 2) for name, value in (("before", before), ("now", now))}
    left, right, top, unit = (118, width - 390, 104, 236) if wide else (92, width - 16, 262, 270)
    high, low = 1.0, -1.42
    zero = top + high * unit
    bottom = zero - low * unit
    pitch = (right - left) / len(classes)
    broad, thin = (58, 34) if wide else (52, 30)
    height = bottom + 104
    turn, start, end = 13.0, 1.6, 7.2  # seconds: whole loop, first dot, last dot
    body, css = [], ""

    def middle(k):
        return left + (k + 0.5) * pitch

    body.append(kit.text("Households per cell: difference from the expected number", 36 if wide else 24, 50, 28 if wide else 25,
                         kit.TEXT, 500))
    for tick in (1.0, 0.5, 0.0, -0.5, -1.0):
        y = zero - tick * unit
        body.append(f'<path stroke="{kit.MUTED if not tick else kit.LINE}" stroke-width="{2 if not tick else 1}"'
                    f' d="M{left} {kit.num(y)}H{right}"/>'
                    + kit.text(_signed(tick, 1), left - 14, y + 8, kit.SMALL, kit.MUTED, anchor="end"))
    for k, name in enumerate(classes):
        x = middle(k)
        body.append(_column(x - broad / 2, zero, broad, before[k] * unit, BEFORE, ' fill-opacity=".62"'))
        most = max(abs(before[k]), abs(now[k]))
        first, last = kit.num(before[k] / most, 3), kit.num(now[k] / most, 3)
        css += (f"@keyframes c{k}{{0%,{kit.num(100 * start / turn)}%{{transform:scaleY({first})}}{kit.num(100 * end / turn)}%,94%"
                f"{{transform:scaleY({last})}}100%{{transform:scaleY({first})}}}}.c{k}{{transform:scaleY({last});"
                f"transform-origin:0 {kit.num(zero)}px;animation:c{k} {kit.num(turn)}s ease-in-out infinite both}}")
        body.append(_column(x - thin / 2, zero, thin, most * unit, kit.RESTORED, f' class="c{k}"'))
        body.append(kit.text(name, x, bottom + 34, kit.SMALL, kit.TEXT, 500, "middle"))
    words = "Published number of households of the cell" if wide else "Published number of households"
    body.append(kit.text(words, (left + right) / 2, bottom + 76, 26 if wide else kit.SMALL, kit.MUTED, anchor="middle"))

    # Households on their way from the classes with too many to those with too few.
    moves = _moves(list(before * cells), list(now * cells))
    css += (f"@keyframes x{{0%{{transform:none}}15%,100%{{transform:translateX(var(--x))}}}}"
            f"@keyframes y{{0%{{transform:none;opacity:0;animation-timing-function:ease-out}}1%{{opacity:1}}"
            f"6%{{transform:translateY(var(--p));animation-timing-function:ease-in}}14%{{opacity:1}}15%,100%"
            f"{{transform:translateY(var(--y));opacity:0}}}}"
            f".x{{animation:x {kit.num(turn)}s linear infinite both}}.y{{animation:y {kit.num(turn)}s infinite both}}")
    dots, last_start = "", end - 0.15 * turn
    for i, (a, b) in enumerate(moves):
        share = i / max(len(moves) - 1, 1)  # the bars have changed by this much when the dot leaves
        delay = start + (last_start - start) * share
        x0, y0 = middle(a), zero - (before[a] + (now[a] - before[a]) * share) * unit
        x1, y1 = middle(b), zero - min(before[b] + (now[b] - before[b]) * share, 0) * unit
        peak = min(y0, zero) - 30 - 9 * (i % 4)
        dots += (f'<g class="x" style="--x:{kit.num(x1 - x0)}px;animation-delay:{kit.num(delay, 2)}s"><circle class="y"'
                 f' style="--p:{kit.num(peak - y0)}px;--y:{kit.num(y1 - y0)}px;animation-delay:{kit.num(delay, 2)}s"'
                 f' cx="{kit.num(x0)}" cy="{kit.num(y0)}" r="{7 if wide else 6}"/></g>')
    body.append(f'<g class="motion" fill="{kit.TEXT}">{dots}</g>')

    # Key of the marks with the number of misplaced households.
    x, y = (right + 56, 150) if wide else (24, 112)
    body.append(kit.lines(("Households in a", "wrong class of cells") if wide else ("Households in a wrong class of cells",), x, y, 25,
                          kit.MUTED))
    y += 98 if wide else 50
    for i, (name, words, color) in enumerate((("before", "previous version", BEFORE), ("now", "this version", kit.RESTORED))):
        line = y + (100 if wide else 46) * i
        value = f"{round(wrong[name], -3):,.0f}"
        body.append(f'<rect x="{kit.num(x)}" y="{line - 21}" width="28" height="22" rx="4" fill="{color}"/>')
        body.append(kit.text(value, x + 46, line, 34, kit.TEXT, 500) + kit.text(words, x + 46, line + 32, 25, kit.MUTED) if wide else
                    kit.text(value, x + 162, line, 30, kit.TEXT, 500, "end") + kit.text(words, x + 180, line, 26, kit.MUTED))
    x, y = (x, y + 216) if wide else (x + 420, y)
    body.append(f'<g class="motion"><circle cx="{kit.num(x + 14)}" cy="{y - 9}" r="7" fill="{kit.TEXT}"/>'
                + kit.lines((f"{DOT:,} households",) if wide else (f"{DOT:,}", "households"), x + 46, y, 25, kit.MUTED) + "</g>")
    description = ("Difference between the households per cell and their expected number, by the published number of the cell. "
                   + "; ".join(f"{c}: {_signed(b, 2)} in the previous and {_signed(n, 2)} in this version"
                               for c, b, n in zip(classes, before, now))
                   + ". Households in a wrong class of cells: " + " and ".join(f"{round(v, -3):,.0f}" for v in wrong.values()) + ".")
    return (kit.document(width, height, "Households per cell of the national file with denoising", description, css, body),
            {"households_in_a_wrong_class": {k: round(v) for k, v in wrong.items()},
             "difference_per_cell": {c: [round(float(b), 3), round(float(n), 3)] for c, b, n in zip(classes, before, now)}})


def estimate(width: int = kit.WIDE, published: int = 3, prediction: float = 4.0) -> tuple[str, dict]:
    """How the published number and the prediction give the estimate, with the former and the present error of the prediction."""
    wide = width == kit.WIDE
    noise = replace(Noise(), gauss_from=_HOUSEHOLDS_GAUSS_FROM)
    true = np.arange(9)
    chance = published_given_true(noise)[published, true]
    shares = (0.1, _HOUSEHOLDS_ERROR)  # smallest error variance per predicted household: other targets, number of households
    variances = [float(applied_variance(prediction, 0.0, share)) for share in shares]
    curves = [np.exp(-((true - prediction) ** 2) / (2 * v)) for v in variances]
    products = [chance * curve / (chance * curve).sum() for curve in curves]
    results = [float(combine(np.array([prediction]), np.array([v]), np.array([float(published)]), noise)[0]) for v in variances]
    if any(abs(p @ true - r) > 5e-3 for p, r in zip(products, results)):
        raise ValueError("the drawn numbers 0 to 8 do not give the estimate of the package")

    left, right, first, row, rise = (520, width - 44, 118, 168, 118) if wide else (24, width - 24, 212, 250, 118)
    pitch = (right - left) / len(true)
    thick = 46 if wide else 40
    turn, change = 12.0, (2.4, 4.4)  # seconds: whole loop, the error grows
    body, css = [], ""

    def middle(value):
        return left + (value + 0.5) * pitch

    def swap(name: str, before: str, now: str) -> str:
        a, b = (kit.num(100 * second / turn) for second in change)
        return (f"@keyframes {name}{{0%,{a}%{{{before}}}{b}%,94%{{{now}}}100%{{{before}}}}}"
                f".{name}{{{now};animation:{name} {kit.num(turn)}s ease-in-out infinite both}}")

    css += swap("old", "opacity:1", "opacity:0") + swap("new", "opacity:0", "opacity:1")
    headline = ("Before: the measured error of the prediction is far too small",
                "Now: a larger error keeps the estimate near the published number")
    edge, size = (44, 34) if wide else (24, 30)
    for name, words, extra in zip(("old", "new"), headline, (" motion", "")):
        body.append(f'<g class="{name}{extra}">{kit.lines(kit.wrap(words, size, width - 2 * edge, 500), edge, 58 if wide else 52, size, kit.TEXT, 500)}</g>')
    deviations = [math.sqrt(v) for v in variances]
    large = 32 if wide else 28  # type size of the titles of the rows

    def title_y(zero):
        return zero - (74 if wide else rise + 64)

    def beside(title, zero, shown):  # a number next to the title of its row
        return kit.text(shown, edge + kit.text_width(title, large, 500) + 16, title_y(zero), large, kit.TEXT, 500)

    rows = ((f"Published number: {published}", ("How often each true number", f"is published as {published}"), kit.PUBLISHED, (chance, chance)),
            (f"Prediction: {prediction:.0f}", ("From all other tables", "of the cell"), kit.PINK, curves),
            ("Estimate:", ("Published number", "times prediction"), kit.RESTORED, products))
    for i, (title, words, color, (before, now)) in enumerate(rows):
        zero = first + i * row + rise
        body.append(kit.text(title, edge, title_y(zero), large, kit.TEXT, 500)
                    + kit.lines(words if wide else (" ".join(words),), edge, title_y(zero) + 36, kit.SMALL, kit.MUTED))
        most = max(before.max(), now.max())
        body.append(f'<path stroke="{kit.LINE}" stroke-width="2" d="M{left} {kit.num(zero)}H{right}"/>')
        for t in true:
            a, b = before[t] / most, now[t] / most
            top = max(a, b)
            if top < 0.004:
                continue
            extra = ""
            if a != b:
                css += swap(f"b{i}{t}", f"transform:scaleY({kit.num(a / top, 3)})", f"transform:scaleY({kit.num(b / top, 3)})")
                css += f".b{i}{t}{{transform-origin:0 {kit.num(zero)}px}}"
                extra = f' class="b{i}{t}"'
            body.append(_column(middle(t) - thick / 2, zero, thick, top * rise, color, extra))
    # Error of the prediction and mean of the estimate, each with its former and its present value.
    zero = first + row + rise
    for name, deviation, extra in zip(("old", "new"), deviations, (" motion", "")):
        body.append(f'<g class="{name}{extra}">{beside(rows[1][0], zero, f"±{deviation:.1f}")}</g>')
    zero = first + 2 * row + rise
    tip, shift = zero - rise - 12, middle(results[0]) - middle(results[1])
    css += swap("m", f"transform:translateX({kit.num(shift)}px)", "transform:none")
    body.append(f'<path stroke="{kit.TEXT}" stroke-width="2.5" stroke-dasharray="3 7" stroke-opacity=".6"'
                f' d="M{kit.num(middle(results[0]))} {kit.num(tip + 4)}V{kit.num(zero)}"/>'
                f'<g class="m"><path stroke="{kit.TEXT}" stroke-width="4" d="M{kit.num(middle(results[1]))} {kit.num(tip)}V{kit.num(zero)}"/></g>')
    for name, value, extra in zip(("old", "new"), results, (" motion", "")):
        body.append(f'<g class="{name}{extra}">{beside(rows[2][0], zero, f"{value:.2f}")}</g>')
    for t in true:
        body.append(kit.text(str(t), middle(t), zero + 36, 26, kit.TEXT, 500, "middle"))
    body.append(kit.text("True number of households of the cell", (left + right) / 2, zero + 78, 26, kit.MUTED, anchor="middle"))
    description = (f"Estimate for a cell with {published} published households whose other tables point to {prediction:.0f}. With an error of "
                   f"{deviations[0]:.1f} households, the estimate is {results[0]:.2f}. With the error of {deviations[1]:.1f} that the rule sets, "
                   f"it is {results[1]:.2f}, closer to the published number.")
    return (kit.document(width, zero + 108, "Estimate of the number of households", description, css, body),
            {"published": published, "prediction": prediction, "smallest_error": [round(d, 3) for d in deviations],
             "estimate": [round(r, 3) for r in results]})
