"""Annual estimate in the Großraum Braunschweig, with the same data in both layouts."""

from tools.readme_figures import svgkit as kit

BLUE, ORANGE = kit.PUBLISHED, kit.RESTORED
PALETTE = ("#20335c", "#285286", "#287bbe", "#3fb2ff", "#83ceff", "#ceecff")
LABEL = kit.text


def square(data, width):
    """Two actual snapshots of a 1 km square, with a pulse at the later roof height."""
    wide = width == kit.WIDE
    cx, cy = (335, 268) if wide else (360, 302)
    h = 530 if wide else 940
    hx, hy = 30, 14
    before, after = [sum(row[i] for row in data["cells"]) for i in [2, 3]]
    scale = 158 / max(max(row[2:]) for row in data["cells"])
    style = kit.loop(
        "prior", "0%,17%,95%,100%{opacity:1}37%,77%{opacity:0}", "9s ease-in-out"
    )
    style += kit.loop(
        "now", "0%,17%,95%,100%{opacity:0}37%,77%{opacity:1}", "9s ease-in-out"
    )
    style += kit.loop(
        "beam",
        "0%,16%{transform:translateY(-125px);opacity:0}22%,49%{opacity:.9}56%,100%{transform:translateY(200px);opacity:0}",
        "9s ease-in-out",
    )
    body = [
        LABEL("Braunschweig", 34, 52, 33, kit.TEXT, 500),
        LABEL("1 km²", 674 if not wide else 635, 51, 26, kit.MUTED, 400, "end"),
    ]
    counts = {(x, y): (a, b) for x, y, a, b in data["cells"]}
    for row in range(19):
        for x in range(max(0, row - 9), min(row + 1, 10)):
            y = row - x
            left, top = cx + (x - y) * hx, cy + (row - 9) * hy
            body.append(
                f'<g transform="translate({left} {top})"><path d="M-29 0 0-13 29 0 0 13Z" fill="{kit.PANEL}" stroke="{kit.LINE}"/>'
            )
            if (x, y) in counts:
                old, new = counts[x, y]
                for n, color, css in (
                    (new, ORANGE, "now"),
                    (old, BLUE, "prior motion"),
                ):
                    height = round(n * scale, 2)
                    body.append(
                        f'<g class="{css}" fill="{color}"><path d="M-26 0v-{height}l26 -12 26 12v{height}l-26 12Z"/>'
                        f'<path d="M-26 0v-{height}l26 12v{height}Z" fill="#000" opacity=".23"/>'
                        f'<path d="M0 12v-{height}l26 -12v{height}Z" fill="#000" opacity=".5"/>'
                        f'<path d="M-26 0l26 -12 26 12 -26 12Z" transform="translate(0 -{height})" stroke="#fff" stroke-opacity=".35"/></g>'
                    )
            body.append("</g>")
    body.append(
        f'<path class="beam motion" d="M{cx - 286} {cy}h572" stroke="#fff" stroke-width="1.5"/>'
    )
    x0, y0 = (705, 75) if wide else (52, 485)
    body += [LABEL("Residents in the same square", x0, y0, 35, kit.TEXT, 500)]
    for i, (date, v, color, css) in enumerate(
        [("15 May 2022", before, BLUE, "prior"), ("31 Dec 2025", after, ORANGE, "now")]
    ):
        y = y0 + 89 + i * 98
        body.extend(
            [
                f'<circle cx="{x0 + 9}" cy="{y - 11}" r="8" fill="{color}"/>',
                LABEL(date, x0 + 36, y, 29),
                LABEL(f"{v:,.1f}", x0 + 515, y + 2, 49, color, 500, "end"),
                f'<path class="{css} motion" d="M{x0} {y + 22}h515" stroke="{color}" stroke-width="3"/>',
            ]
        )
    facts = [
        ("100 m cells", len(counts)),
        ("Estimated change", f"{after - before:+,.1f}"),
        ("Limit per cell in the final fit", "5%"),
    ]
    for j, (key, value) in enumerate(facts):
        y = y0 + 269 + 52 * j
        body.extend(
            [
                LABEL(key, x0, y, 26, kit.MUTED),
                LABEL(
                    str(value),
                    x0 + 515,
                    y,
                    29,
                    kit.GREEN if j == 1 else kit.TEXT,
                    500,
                    "end",
                ),
            ]
        )
    body.append(
        LABEL("Column height shows residents per cell.", 34, h - 29, 23, kit.MUTED)
    )
    title = "A Braunschweig square at two dates"
    return kit.document(
        width,
        h,
        title,
        "Blue shows the harmonized census. Orange shows the 2025 estimate. The same scale applies to both dates.",
        style,
        body,
    ), dict(
        parent=data["parent"],
        cells=len(counts),
        census=round(before),
        estimate=round(after),
    )


def region(data, width):
    """Link the seven municipalities with prior information to their independent register comparisons."""
    wide = width == kit.WIDE
    height = 720 if wide else 1300
    body = [
        LABEL("Greater Braunschweig", 34, 55, 36, kit.TEXT, 500),
        LABEL("31 Dec 2025", width - 34, 54, 26, kit.MUTED, 400, "end"),
    ]
    step = 4.05
    x0, y0 = (95, 94) if wide else (34, 100)
    for i, color in enumerate(PALETTE):
        path = "".join(
            f"M{x0 + x * step:.1f} {y0 + y * step:.1f}h3.75v3.75h-3.75Z"
            for x, y, k in data["squares"]
            if i == k
        )
        body.append(f'<path fill="{color}" d="{path}"/>')
    style = kit.loop(
        "flash", "0%,14%,100%{opacity:0}4%,9%{opacity:1}", "14s ease-in-out"
    )
    style += kit.loop(
        "pulse", "0%{r:7px;opacity:1}14%,100%{r:28px;opacity:0}", "14s ease-out"
    )
    x, y = (530, 117) if wide else (34, 742)
    for j, (city, px, py, n, score) in enumerate(data["towns"]):
        yy = y + 98 + j * 62
        mx, my = x0 + px * step + 2, y0 + py * step + 2
        delay = f' style="animation-delay:{2 * j}s"'
        body.extend(
            [
                f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="6.8" fill="{ORANGE}" stroke="{kit.BACKGROUND}" stroke-width="2"/>',
                f'<circle class="pulse motion" cx="{mx:.1f}" cy="{my:.1f}" r="8" fill="none" stroke="{ORANGE}" stroke-width="3"{delay}/>',
                f'<rect class="flash motion" x="{x - 9}" y="{yy - 32}" width="653" height="48" rx="10" fill="#392934"{delay}/>',
                LABEL(city, x, yy, 27),
                LABEL(str(n), x + 263, yy, 25, kit.MUTED, 400, "end"),
                f'<rect x="{x + 298}" y="{yy - 17}" width="{score * 5.7:.1f}" height="15" rx="6" fill="{BLUE}"/>',
                f'<rect class="flash motion" x="{x + 298}" y="{yy - 17}" width="{score * 5.7:.1f}" height="15" rx="6" fill="{ORANGE}"{delay}/>',
                LABEL(f"{score:.2f}", x + 632, yy, 27, kit.TEXT, 500, "end"),
            ]
        )
    body.extend(
        [
            LABEL("Mean absolute error", x, y, 34, kit.TEXT, 500),
            LABEL("Districts", x + 263, y + 44, 23, kit.MUTED, 400, "end"),
            LABEL("Residents per district", x + 632, y + 44, 23, kit.MUTED, 400, "end"),
        ]
    )
    sx, sy = (531, 661) if wide else (390, 175)
    for j, (value, unit) in enumerate(
        [
            (data["municipalities"], "municipalities"),
            (data["residents"], "residents"),
            (data["cell_count"], "100 m cells"),
        ]
    ):
        xx = sx + 227 * j if wide else sx
        yy = sy if wide else sy + 154 * j
        body.extend(
            [
                LABEL(f"{value:,}", xx, yy, 35 if wide else 43, kit.GREEN, 500),
                LABEL(unit, xx, yy + 33, 23, kit.MUTED),
            ]
        )
    for i, color in enumerate(PALETTE):
        body.append(
            f'<rect x="{34 + i * 62}" y="649" width="59" height="10" rx="3" fill="{color}"/>'
        )
    body.extend(
        [
            LABEL("0", 34, 692, 22, kit.MUTED),
            LABEL("Residents per km²", 220, 692, 22, kit.MUTED, 400, "middle"),
            LABEL("3,000+", 405, 692, 22, kit.MUTED, 400, "end"),
        ]
    )
    title = "The annual estimate and the district check"
    return kit.document(
        width,
        height,
        title,
        "Dots mark municipalities with district priors. Bars show absolute error after matching municipal totals.",
        style,
        body,
    ), dict(
        squares=len(data["squares"]),
        districts=sum(t[3] for t in data["towns"]),
        towns=data["towns"],
    )
