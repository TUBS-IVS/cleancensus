"""Published and harmonized 100 m counts, plus the household and heating fuel examples."""

from tools.readme_figures import svgkit as kit
from tools.readme_figures.svgkit import box, document, end, lock, loop, num, path, point, text


def legend(x, y):
    return (
        box(x, y - 18, 24, 18, kit.PUBLISHED, 4)
        + text("Published", x + 36, y, 25, kit.MUTED, 500)
        + box(x + 180, y - 18, 24, 18, kit.RESTORED, 4)
        + text("Harmonized", x + 216, y, 25, kit.MUTED, 500)
    )


def head(width, title, subtitle):
    wide = width == 1280
    return [
        text(title, 36, 55, 36 if wide else 32, kit.TEXT, 500),
        text(subtitle, 36, 96, 26 if wide else 24, kit.MUTED),
        legend(width - 435 if wide else 36, 55 if wide else 146),
    ]


def national(entries, topics, width):
    """Compare category sums across the national grid, with a separate axis for each pair."""
    groups = [(row["topic"], row["lines"], row["harmonized"]) for row in entries]
    wide = width == 1280
    title = "What do the 100 m cells add up to?"
    body = head(width, title, "Germany, 15 May 2022  /  Sum of categories in millions")
    top = 132 if wide else 180
    cols = 3 if wide else 2
    gap = 20
    w = (width - 72 - (cols - 1) * gap) / cols
    h = 230
    style = ""
    desc = []
    facts = {}
    for i, (name, lines, after) in enumerate(groups):
        x = 36 + i % cols * (w + gap)
        y = top + (i // cols) * (h + gap)
        before = topics[name]["100m"]
        facts[name] = {"published": before, "harmonized": after}
        desc.append(" ".join(lines) + f", published {before:,}, harmonized {after:,.0f}.")
        body.extend(
            [
                box(x, y, w, h, kit.PANEL, 16),
                kit.lines(lines, x + 22, y + 40, 28 if wide else 25, kit.TEXT, 500, spacing=1.16),
            ]
        )
        run = w - 144
        for j, (v, color) in enumerate(((before, kit.PUBLISHED), (after, kit.RESTORED))):
            line = y + 110 + 57 * j
            body.append(box(x + 22, line, run, 22, kit.LINE))
            bar = box(x + 22, line, run * v / max(before, after), 22, color)
            if j:
                pct = 10 + 2 * i
                style += loop(
                    f"bar{i}",
                    f"0%,{pct}%{{transform:scaleX({before / after:.6f})}}{pct + 27}%,88%{{transform:none}}100%{{transform:scaleX({before / after:.6f})}}",
                    "7s ease-in-out",
                    f"transform-origin:{num(x + 22)}px 0;",
                )
                bar = f'<g class="bar{i}">{bar}</g>'
            body.extend([bar, text(f"{v / 1e6:.2f}", x + w - 21, line + 21, 28, color, 500, "end")])
    return document(
        width, top + ((len(groups) + cols - 1) // cols) * (h + gap) + 16, title, " ".join(desc), style, body
    ), facts


def small_cells(entries, width):
    """Grouped shares have the same denominator for the published and fitted counts."""
    bins = [(r["group"], r["cells"], r["published_mean"], r["visible_mean"], r["harmonized_mean"]) for r in entries]
    wide = width == 1280
    title = "Households in small cells"
    body = head(width, title, "Sum of the six size classes as a share of the published total")
    left, right = 100, width - 40
    top = 132 if wide else 174
    pitch = (right - left) / len(bins)
    tall = 305
    zero = top + tall + 65
    style = ""
    desc = []
    for tick in (0, 25, 50, 75, 100):
        y = zero - tick * tall / 100
        body.extend(
            [
                f'<path d="M{left} {y}H{right}" fill="none" stroke="{kit.MUTED if tick == 100 else kit.LINE}" stroke-width="2"/>',
                text(str(tick) + "%", left - 14, y + 8, 23, kit.MUTED, 400, "end"),
            ]
        )
    for i, (label, n, total, raw, fit) in enumerate(bins):
        middle = left + pitch * (i + 0.5)
        w = pitch * 0.245
        desc.append(f"{label} households, {raw / total:.1%} published and {fit / total:.1%} harmonized.")
        for j, (amount, color) in enumerate([(raw, kit.PUBLISHED), (fit, kit.RESTORED)]):
            x = middle + (-w - 3 if not j else 3)
            h = tall * amount / total
            bar = box(x, zero - h, w, h, color, 3)
            if j:
                pct = 10 + i * 2
                style += loop(
                    f"size{i}",
                    f"0%,{pct}%{{transform:scaleY({raw / fit:.5f})}}{pct + 30}%,90%{{transform:none}}100%{{transform:scaleY({raw / fit:.5f})}}",
                    "7s ease-in-out",
                    f"transform-origin:0 {zero}px;",
                )
                bar = f'<g class="size{i}">{bar}</g>'
            body.append(bar)
            if wide:
                body.append(
                    text(
                        f"{amount / total * 100:.1f}",
                        middle + (-6 if not j else 6),
                        zero - h - 15,
                        23,
                        color,
                        500,
                        "end" if not j else "start",
                    )
                )
        body.append(text(label, middle, zero + 36, 24, kit.TEXT, 500, "middle"))
    body.append(text("Published household total per 100 m cell", (left + right) / 2, zero + 84, 26, kit.MUTED, 400, "middle"))
    y = zero + 115
    body.extend(
        [
            box(36, y, width - 72, 90 if wide else 123, kit.PANEL, 14),
            text(f"{bins[0][1]:,} cells with 3 households", 62, y + 54 if wide else y + 44, 27, kit.TEXT, 500),
        ]
    )
    x = width - 665 if wide else 62
    z = y + 55 if wide else y + 94
    body.extend(
        [
            text(f"{bins[0][3]:.2f}", x, z, 35, kit.PUBLISHED, 500),
            f'<path d="M{x + 90} {z - 10}h38m-11 -10l11 10 -11 10" stroke="{kit.MUTED}" stroke-width="3" fill="none"/>',
            text(f"{bins[0][4]:.2f}", x + 148, z, 35, kit.RESTORED, 500),
            text("households per cell on average", x + 242, z, 25, kit.TEXT, 400),
        ]
    )
    return document(width, y + (125 if wide else 157), title, " ".join(desc), style, body), entries


def household_gain(data, width):
    """The two thresholds use the same set of cells and the same 40 percent scale."""
    n = data["comparable_cells"]
    wide = width == 1280
    title = "Do the households fit the population?"
    body = head(width, title, f"{n:,} cells with published population and household totals")
    w = (width - 100) / 2 if wide else width - 72
    style = ""
    desc = []
    for i, (threshold, before, after) in enumerate([(1, *data["above_one"]), (5, *data["above_five"])]):
        x, y = (36 + i * (w + 28), 132) if wide else (36, 178 + 278 * i)
        title2 = "Short by more than " + ("one person" if i == 0 else "five people")
        desc.append(f"{title2} in {before:,} cells as published and {after:,} after harmonization.")
        body.extend([box(x, y, w, 254, kit.PANEL, 18), text(title2, x + 26, y + 43, 29, kit.TEXT, 500)])
        run = w - 52
        for j, (count, color) in enumerate(((before, kit.PUBLISHED), (after, kit.RESTORED))):
            line = y + 98 + j * 85
            end = run * count / n / 0.4
            body.extend(
                [
                    text(("Published", "Harmonized")[j], x + 26, line, 26, color, 500),
                    text(f"{count:,} cells", x + w - 165, line, 27, kit.TEXT, 500, "end"),
                    text(f"{count / n:.2%}", x + w - 26, line, 28, color, 500, "end"),
                    box(x + 26, line + 16, run, 20),
                    box(x + 26, line + 16, end, 20, color),
                ]
            )
            if not j:
                start = end
        style += loop(
            f"drop{i}",
            f"0%,8%{{opacity:0;transform:none}}16%{{opacity:1;transform:none}}52%,74%{{transform:translateX(-{num(start - end)}px);opacity:1}}90%,100%{{transform:translateX(-{num(start - end)}px);opacity:0}}",
            "6s ease-in-out",
        )
        body.append(
            f'<g class="motion drop{i}"><path d="M{num(x + 26 + start)} {y + 191}v36" stroke="{kit.TEXT}" stroke-width="4" stroke-linecap="round"/></g>'
        )
    bottom = 433 if wide else 758
    body.extend(
        [
            text("0", 36, bottom, 24, kit.MUTED, 500),
            text("Share of cells  /  same scale in both panels", width / 2, bottom, 24, kit.MUTED, 400, "middle"),
            text("40%", width - 36, bottom, 24, kit.MUTED, 500, "end"),
        ]
    )
    return document(width, bottom + 30, title, " ".join(desc), style, body), {
        k: data[k] for k in ("comparable_cells", "above_one", "above_five")
    }


def _flows(electricity, gas):
    """Proportional bands for the last transfer, summed across the square."""
    amount = electricity[0] - electricity[1]
    to_gas = gas[1] - gas[0]
    rest = amount - to_gas
    body = []
    left, right = 220, 495
    start, end = 230, 160
    scale = 116 / amount
    mid = start + to_gas * scale / 2
    split = start + to_gas * scale
    body.extend(
        [
            text("Electricity", 36, 218, 30, kit.TEXT, 500),
            text(f"−{amount:.2f}", 36, 268, 42, kit.RESTORED, 500),
            text("Gas", right + 34, end - 10, 30, kit.TEXT, 500),
            text(f"+{to_gas:.2f}", right + 34, end + 39, 40, kit.PUBLISHED, 500),
            text("Other fuels", right + 34, 313, 28, kit.TEXT, 500),
            text(f"+{rest:.2f}", right + 34, 357, 38, kit.GREEN, 500),
        ]
    )
    style = kit.loop("flow", "from{stroke-dashoffset:0}to{stroke-dashoffset:-100}", "2.4s linear")
    # Use equal visual units on the two sides. Dotted center lines show direction only.
    for a, b, thick, color in [
        (mid - 58, end, to_gas * scale, kit.PUBLISHED),
        ((split + start + 116) / 2 - 58, 326, rest * scale, kit.GREEN),
    ]:
        dx = (right - left) * 0.52
        curve = f"M{left} {num(a)}C{num(left + dx)} {num(a)} {num(right - dx)} {num(b)} {right} {num(b)}"
        body.extend(
            [
                f'<path d="{curve}" stroke="{color}" stroke-width="{num(thick)}" stroke-opacity=".28" fill="none"/>',
                f'<path d="{curve}" class="motion flow" fill="none" stroke="{color}" stroke-width="3"'
                ' stroke-dasharray="6 44" stroke-linecap="round"/>',
                f'<rect x="{right}" y="{num(b - thick / 2)}" width="10" height="{num(thick)}" rx="2" fill="{color}"/>',
            ]
        )
    body.append(f'<rect x="{left - 10}" y="{start - 58}" width="10" height="116" rx="3" fill="{kit.RESTORED}"/>')
    return style, "".join(body)


def fuel_transfer(data, info, width):
    """Distinguish one observed square in Bochum from the national fuel check."""
    grid = data["coverage"]
    wide = width == kit.WIDE
    css, curves = _flows(data["electricity"], data["gas"])
    title = "Balancing heating fuels"
    body = [text(title, 36, 55, 36 if wide else 32, kit.TEXT, 500)]
    if wide:
        body.append(end("Bochum  /  One 1 km square", width - 36, 53, 26, kit.MUTED))
    else:
        body.append(text("Bochum  /  One 1 km square", 36, 96, 26, kit.MUTED))

    x, y = 36, (104 if wide else 134)
    pitch = 28 if wide else 29
    for i, row in enumerate(grid):
        for j, k in enumerate(row):
            a, b = x + pitch * j, y + pitch * i
            if k == "*":
                body.append(box(a, b, pitch - 4, pitch - 4, kit.PUBLISHED, 4, 'fill-opacity=".65"'))
                body.append(
                    box(
                        a,
                        b,
                        pitch - 4,
                        pitch - 4,
                        kit.PUBLISHED,
                        4,
                        f'class="motion scan" style="animation-delay:{(i + j) * 0.10:.2f}s"',
                    )
                )
            else:
                body.append(box(a, b, pitch - 4, pitch - 4, kit.PANEL, 4))
    css += loop("scan", "0%,100%{opacity:0}10%{opacity:1}26%,85%{opacity:0}", "4.8s linear")
    fr = 336 if wide else 361
    body.extend(
        [
            text(str(data["children"]), fr, y + 76, 60, kit.PUBLISHED, 500),
            text("cells in the file", fr, y + 114, 25, kit.TEXT, 500),
            text(str(100 - data["children"]), fr, y + 197, 46, kit.MUTED, 500),
            text("without a row", fr, y + 235, 25, kit.MUTED, 400),
        ]
    )
    if wide:
        body.append(path("M535 104V380", kit.LINE, 2))
    else:
        body.append(path("M36 454H684", kit.LINE, 2))
    body.append(f'<g transform="translate({546 if wide else 0} {7 if wide else 374})">{curves}</g>')
    yy = 427 if wide else 785
    body.extend(
        [
            lock(47, yy - 6, kit.GREEN),
            text(f"Dwelling totals stay fixed in all {data['children']} cells", 71, yy, 26, kit.GREEN, 500),
        ]
    )
    if wide:
        body.append(end("Final adjustment in dwelling equivalents", width - 36, yy, 24, kit.MUTED, 400))
    else:
        body.append(text("Final adjustment in dwelling equivalents", 71, yy + 40, 24, kit.MUTED, 400))
    y = 468 if wide else 866
    body.append(box(0, y, width, 181 if wide else 290, kit.PANEL, 0))
    body.append(text("Germany", 36, y + 47, 30, kit.TEXT, 500))
    body.append(end("Dwellings by heating fuel", width - 36, y + 46, 24, kit.MUTED, 400))
    for i, (val, capt) in enumerate(
        [
            (info["squares"], "squares checked"),
            (info["corrected_squares"], "squares adjusted"),
            (info["changed_cells"], "cells adjusted"),
            (info["violations_after"], "outside tolerance"),
        ]
    ):
        x = 36 + (i if wide else i % 2) * (303 if wide else 334)
        t = y + 108 + (0 if wide else i // 2 * 104)
        if i and (wide or i % 2):
            body.append(path(f"M{x - 28} {t - 34}v77", kit.LINE, 2))
        body.extend(
            [
                text(f"{int(val):,}", x, t, 40, kit.GREEN if i == 3 else kit.TEXT, 500),
                text(capt, x, t + 39, 25, kit.MUTED, 400),
            ]
        )
    return document(
        width,
        y + (181 if wide else 290),
        title,
        f"One square in Bochum contains {data['children']} recorded cells. Their dwelling totals stay fixed. "
        f"Across Germany {info['corrected_squares']} of {int(info['squares']):,} comparable squares needed a final fuel adjustment, "
        f"affecting {int(info['changed_cells']):,} cells. {info['violations_after']} discrepancies remain outside tolerance.",
        css,
        body,
    ), {k: data[k] for k in ("square", "children", "electricity", "gas", "coverage")} | {"national": info}


def household_mix(width):
    """Synthetic illustration, verified against the household solver in the figure tests."""
    wide = width == kit.WIDE
    title = "Which household sizes fit?"
    body = [
        text(title, 36, 55, 36, kit.TEXT, 500),
        text(
            "Illustration  /  Two 100 m cells in the same municipality and 1 km square"
            if wide
            else "Illustration  /  Same municipality and 1 km square",
            36,
            98,
            25,
            kit.MUTED,
        ),
    ]
    css = ""

    def tile(x, y, n):
        color = kit.PUBLISHED if n == 2 else kit.RESTORED
        d = "M-26 -4L0 -23 26 -4V22H-26Z"
        out = path(d, color, 2.4, 'fill-opacity=".12"').replace('fill="none"', f'fill="{color}"')
        for k in range(n):
            pos = (k - (n - 1) / 2) * 14
            out += point(pos, 1, 4.4, color) + path(f"M{pos - 4} 14v-3q4 -7 8 0v3", color, 2.6)
        return f'<g transform="translate({x} {y})">{out}</g>'

    for j, (count, label) in enumerate([(2, "2 people"), (3, "3 people")]):
        x = (width - 363 if wide else 64) + j * 180
        y = 46 if wide else 154
        body.extend([tile(x, y, count), text(label, x + 40, y + 9, 24, kit.TEXT, 500)])
    # State 0 is the first fit. Each subsequent state exchanges two size weights.
    for i in range(10):
        a, b = 15 + (i - 1) * 5, 15 + i * 5
        if i == 0:
            frames = "0%,14.99%{opacity:1}15%,96.99%{opacity:0}97%,100%{opacity:1}"
        elif i == 9:
            frames = "0%,54.99%{opacity:0}55%,96.99%{opacity:1}97%,100%{opacity:0}"
        else:
            frames = f"0%,{a - 0.01}%{{opacity:0}}{a}%,{b - 0.01}%{{opacity:1}}{b}%,100%{{opacity:0}}"
        css += loop(f"step{i}", frames, "10s linear", "opacity:" + ("1" if i == 9 else "0") + ";")
    for i in range(9):
        t = 15 + i * 5
        css += loop(
            f"old{i}", f"0%,{t - 1}%{{opacity:1}}{t + 1}%,96%{{opacity:0}}98%,100%{{opacity:1}}", "10s linear", "opacity:0;"
        )
        css += loop(f"new{i}", f"0%,{t - 1}%{{opacity:0}}{t + 1}%,96%{{opacity:1}}98%,100%{{opacity:0}}", "10s linear")
        css += loop(f"high{i}", f"0%,{t - 2}%{{opacity:0}}{t}%{{opacity:.4}}{t + 4}%,100%{{opacity:0}}", "10s ease-out")
    w = (width - 100) / 2 if wide else width - 72
    for j in range(2):
        x, y = (36 + j * (w + 28), 137) if wide else (36, 208 + j * 355)
        body.extend(
            [
                box(x, y, w, 334, kit.PANEL, 18),
                text("Cell " + ("A" if not j else "B"), x + 23, y + 45, 31, kit.TEXT, 500),
                lock(x + 171, y + 37, kit.GREEN),
                text(f"{24 + 10 * j} residents  /  12 households", x + 195, y + 45, 25, kit.GREEN, 500),
            ]
        )
        for k in range(12):
            xx = x + 32 + (k % 6 + 0.5) * (w - 64) / 6
            yy = y + 108 + (k // 6) * 70
            if k < 9:
                body.append(point(xx, yy, 34, kit.TEXT, f'class="motion high{k}"'))
                body.append(f'<g class="old{k}">' + tile(xx, yy, 3 - j) + "</g>")
                body.append(f'<g class="new{k}">' + tile(xx, yy, 2 + j) + "</g>")
            else:
                body.append(tile(xx, yy, 3 - j))
        body.extend(
            [
                path(f"M{x + 24} {y + 224}H{x + w - 24}", kit.LINE, 2),
                text("Minimum residents needed", x + 24, y + 266, 25, kit.MUTED),
                text("Shortfall", x + 24, y + 307, 25, kit.MUTED),
            ]
        )
        for i in range(10):
            need = 36 - i if not j else 24 + i
            gap = max(0, need - (24 + 10 * j))
            body.append(
                f'<g class="step{i}">'
                + end(str(need), x + w - 24, y + 267, 30)
                + end(str(gap), x + w - 24, y + 309, 30, kit.RESTORED if gap else kit.GREEN)
                + "</g>"
            )
    sy = 518 if wide else 960
    body.extend([text("Total shortfall", 36, sy, 29, kit.TEXT, 500), end("12 down to 3", width - 36, sy, 29, kit.RESTORED)])
    dx = (width - 72) / 12
    for k in range(12):
        x = 36 + k * dx
        body.append(box(x, sy + 28, dx - 6, 26, kit.LINE, 5))
        if k < 3:
            body.append(box(x, sy + 28, dx - 6, 26, kit.RESTORED if k == 2 else kit.MUTED, 5))
        else:
            body.append(box(x, sy + 28, dx - 6, 26, kit.RESTORED, 5, f'class="old{11 - k}"'))
    body.append(text("2 cannot be resolved", 36, sy + 96, 25, kit.MUTED, 500))
    body.append(
        end(
            "9 of 10 removed  /  90%" if not wide else "90% of the possible reduction  /  9 of 10",
            width - 36,
            sy + 96,
            25,
            kit.GREEN,
        )
    )
    return document(
        width,
        sy + 134,
        title,
        "Illustrative solver result. The initial minimum population shortfall is 12. The smallest possible shortfall is 2. Reconciling household size estimates removes 9 of the 10 avoidable units, leaving 3. Both cells keep their population and 12 households.",
        css,
        body,
    ), {"population": [24, 34], "households": [12, 12], "initial_shortfall": 12, "minimum": 2, "final_shortfall": 3}
