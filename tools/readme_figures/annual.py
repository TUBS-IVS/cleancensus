"""Annual estimate in the Großraum Braunschweig, with the same data in both layouts."""

from tools.readme_figures import svgkit as kit

BLUE, ORANGE = kit.PUBLISHED, kit.RESTORED
PALETTE = ("#20335c", "#285286", "#287bbe", "#3fb2ff", "#83ceff", "#ceecff")
LABEL = kit.text


def method(data, width):
    """Trace one optional update in four beats. The two surfaces are schematic."""
    wide = width == kit.WIDE
    h = 530 if wide else 1154
    body = [LABEL("From census to year end", 34, 54, 35, kit.TEXT, 500),
            kit.end("Optional", width - 34, 53, 26, kit.MUTED)]
    css = kit.loop("outline", "0%{stroke-dashoffset:100}17%,100%{stroke-dashoffset:0}",
                   "12s ease", "stroke-dasharray:100;")
    css += kit.loop("band", "0%,16%,40%,100%{transform:none}26%,31%{transform:translateX(10px)}", "12s ease")
    css += kit.loop("check", "0%,67%{opacity:.42}75%,100%{opacity:1}", "12s ease")
    css += kit.loop("route", "0%,41%{stroke-dashoffset:64;opacity:.5}69%,100%{stroke-dashoffset:0;opacity:1}",
                    "12s ease", "stroke-dasharray:8 8;")
    # Feet of the same four-by-four plate, in the same orientation.
    for i, (color, date, tag) in enumerate([(BLUE, "15 May 2022", "Census"), (ORANGE, "31 Dec 2025", "Estimate")]):
        x, y = ((218 + i * 844, 280) if wide else (360, 244 + i * 729))
        body += [kit.mid(date + "  ·  " + tag, x, y - 146, 30, color, 500)]
        rim = "M0 -84L174 0 0 84 -174 0Z"
        body += [f'<g transform="translate({x} {y})">',
                 f'<path d="M-174 0L0 84 174 0V12L0 96 -174 12Z" fill="{color}" opacity=".28"/>',
                 f'<path d="{rim}" fill="{kit.PANEL}" stroke="{color}" stroke-width="2"/>']
        for u in range(1, 4):
            body += [kit.path(f"M{43.5*u} {-84+21*u}l-174 84M{-43.5*u} {-84+21*u}l174 84", kit.LINE, 2)]
        for j, (u, v, floors) in enumerate([(0, 0, 1), (2, 0, 2), (1, 1, 3), (0, 2, 2), (2, 2, 1), (3, 1, 1)]):
            dx, dy = (u-v)*43.5, (u+v-3)*21
            rise = 12 * (floors + (i if j in (1, 5) else 0))
            name = f"rise{i}{j}"
            t = (40 if i else 0) + j * 3
            css += kit.loop(name, f"{t}%{{opacity:.6}}{t+10}%,100%{{opacity:1}}", "12s ease")
            body += [f'<g class="{name}" transform="translate({dx} {dy})" fill="{color}">',
                     f'<path d="M-24 0v-{rise}l24 12v{rise}Z" opacity=".62"/>',
                     f'<path d="M24 0v-{rise}l-24 12v{rise}Z" opacity=".32"/>',
                     f'<path d="M-24 -{rise}l24 -12 24 12 -24 12Z"/></g>']
        body += [kit.path(rim, color, 3, 'pathLength="100" class="outline motion"'), "</g>"]
        if i:
            body += ['<g class="check">', kit.lock(x-148, y+139, kit.GREEN),
                     LABEL("Municipal total matched", x-121, y+145, 25, kit.GREEN, 500), "</g>"]
        else:
            body += [kit.box(x-132, y+112, 264, 46, kit.PANEL, 11),
                     kit.mid("Original files kept", x, y+143, 25, BLUE, 500)]
    x, y = (640, 105) if wide else (360, 433)
    body += [kit.box(x-188, y, 376, 235, kit.PANEL, 19), kit.mid("Year-end totals", x, y+43, 30, kit.TEXT, 500)]
    for j, txt in enumerate(("Residents", "Age", "Sex", "Dwellings")):
        dy = y + 84 + 39*j
        body += ['<g class="band">' if j == 1 else "<g>", LABEL(txt, x-150, dy, 24),
                 kit.path(f"M{x+6} {dy-7}h109", kit.LINE, 5), kit.lock(x+141, dy-6, kit.GREEN), "</g>"]
    for sign in (-1, 1):
        turn = "0" if wide else "90"
        cx, cy = (x+sign*220, y+123) if wide else (x+206, 406 if sign < 0 else 787)
        body += [f'<g transform="translate({cx} {cy}) rotate({turn})">',
                 kit.path("M-18 0h36m-9 -9l9 9 -9 9", ORANGE if sign > 0 else BLUE, 3), "</g>"]
    body += [kit.mid("Buildings and households", x, y+276, 27, kit.TEXT, 500)]
    if wide:
        body += [kit.path("M640 399v26h231q22 0 22 -22v-52", kit.VIOLET, 2.5, 'class="route"'),
                 kit.mid("Earlier district counts · optional", x, 472, 25, "#c2baff")]
    else:
        body += [kit.path("M554 694h45v53h-33", kit.VIOLET, 2.5, 'class="route"'),
                 kit.mid("Earlier district counts · optional", x, 752, 25, "#c2baff")]
    return kit.document(width, h, "How a census grid becomes a year-end estimate",
                        "Buildings guide the distribution. The municipality supplies totals. Earlier district counts are optional.",
                        css, body), dict(census="2022-05-15", estimate="2025-12-31", municipalities=data["municipalities"])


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
        ("Population basis", "All residents"),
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
        parent=data["parent"], grid_sha256=data["grid_sha256"],
        cells=len(counts),
        census=round(before),
        estimate=round(after),
    )


def region(data, width):
    """Mark the example square and the two uses of local records."""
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
    ex, ey = data["example"]
    mx, my = x0 + ex * step + 2, y0 + ey * step + 2
    body += [kit.box(mx-6, my-6, 12, 12, "none", 1, 'stroke="white" stroke-width="2"'),
             f'<circle class="pulse motion" cx="{mx}" cy="{my}" r="6" fill="none" stroke="white" stroke-width="3"/>']
    for j, (city, px, py, n, use) in enumerate(data["towns"]):
        yy = y + 98 + j * 62
        mx, my = x0 + px * step + 2, y0 + py * step + 2
        delay = f' style="animation-delay:{1.2 + 1.8 * j}s"'
        body.extend(
            [
                f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="5.6" fill="{ORANGE if use == "trend" else kit.VIOLET}" stroke="{kit.BACKGROUND}" stroke-width="2"/>',
                f'<circle class="pulse motion" cx="{mx:.1f}" cy="{my:.1f}" r="8" fill="none" stroke="{ORANGE}" stroke-width="3"{delay}/>',
                f'<rect class="flash motion" x="{x - 9}" y="{yy - 32}" width="653" height="48" rx="10" fill="#392934"{delay}/>',
                LABEL(city, x, yy, 27),
                LABEL(str(n), x + 263, yy, 25, kit.MUTED, 400, "end"),
                kit.point(x+342, yy-9, 8, ORANGE) if use == "trend"
                else kit.box(x+334, yy-17, 16, 16, kit.VIOLET, 2),
                LABEL("2022 to 2024 trend" if use == "trend" else "2024 level", x+373, yy, 25),
            ]
        )
    body.extend(
        [
            LABEL("Local inputs", x, y, 34, kit.TEXT, 500),
            LABEL("Districts", x + 263, y + 44, 23, kit.MUTED, 400, "end"),
            LABEL("Use in the estimate", x + 579, y + 44, 23, kit.MUTED, 400, "end"),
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
            LABEL("Residents in grid", 220, 692, 22, kit.MUTED, 400, "middle"),
            LABEL("3,000+", 405, 692, 22, kit.MUTED, 400, "end"),
        ]
    )
    title = "The annual estimate and the district check"
    return kit.document(
        width,
        height,
        title,
        "Five municipalities supply changes and two supply counts. A white square marks the example.",
        style,
        body,
    ), dict(
        squares=len(data["squares"]),
        districts=sum(t[3] for t in data["towns"]),
        towns=data["towns"], grid_sha256=data["grid_sha256"], example=data["example"],
    )
