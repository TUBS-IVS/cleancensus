"""A household size bound and a worked estimate for one cell."""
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


def _column(x: float, zero: float, width: float, rise: float, color: str, extra: str = "") -> str:
    """Bar from the zero line up (positive ``rise``) or down, rounded at its end only."""
    r, up = min(5.0, abs(rise)), 1 if rise > 0 else -1
    n = kit.num
    return (f'<path fill="{color}"{extra} d="M{n(x)} {n(zero)}v{n(-up * (abs(rise) - r))}q0 {n(-up * r)} {n(r)} {n(-up * r)}'
            f'h{n(width - 2 * r)}q{n(r)} 0 {n(r)} {n(up * r)}v{n(up * (abs(rise) - r))}z"/>')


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
