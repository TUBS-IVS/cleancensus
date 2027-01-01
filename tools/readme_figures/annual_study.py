"""Show the national experiment and the optional district fit at their actual scales."""

from tools.readme_figures import svgkit as kit

BLUE, GOLD, GREEN = kit.PUBLISHED, kit.RESTORED, kit.GREEN
TEXT, MUTED, PANEL, LINE = kit.TEXT, kit.MUTED, kit.PANEL, kit.LINE
label = kit.text


def network(x, y, width, height):
    """Schematic of the two hidden layers. The number of dots is illustrative."""
    layers = []
    for i, count in enumerate([4, 6, 4, 1]):
        layers.append([(round(x + i * width / 3), round(y + height * (0.5 + (j - (count - 1) / 2) / 5)))
                       for j in range(count)])
    body = []
    for i, (left, right) in enumerate(zip(layers, layers[1:])):
        paths = "".join(f"M{a} {b}L{c} {d}" for a, b in left for c, d in right)
        body += [f'<path d="{paths}" stroke="{LINE}" stroke-width="1.7"/>',
                 f'<path class="signal motion" style="animation-delay:{i * .65:.2f}s" '
                 f'd="{paths}" stroke="{kit.VIOLET}" stroke-width="2.3"/>']
    for i, layer in enumerate(layers):
        for cx, cy in layer:
            color = [BLUE, kit.VIOLET, kit.PINK, GREEN][i]
            body.append(f'<circle cx="{cx}" cy="{cy}" r="6" fill="{color}"/>')
    return body


def weights(data, width):
    """Distinguish a cell-level prediction from the residential score of one footprint."""
    demo = data["illustration"]
    age, housing, w = demo["age"], demo["housing"], demo["weight"]
    mixed = [(1-w)*a + w*b for a, b in zip(age, housing, strict=True)]
    if not 0 <= w <= 1 or len(age) != 3 or any(sum(row) != demo["municipality"] for row in (age, housing, mixed)):
        raise ValueError("Both inputs and the blend must cover the same municipality")
    wide = width == kit.WIDE
    h = 770 if wide else 1190
    body = [label("How buildings guide the estimate", 34, 54, 34, TEXT, 500),
            kit.end("Example", width-34, 54, 24, MUTED)]
    css = ""
    for name, a, b in (("cell", 20, 43), ("tree", 43, 64), ("mix", 64, 86), ("total", 86, 100)):
        css += kit.loop(name, f"0%,{a}%{{opacity:.4}}{a+5}%,{b}%{{opacity:1}}100%{{opacity:.72}}", "14s ease")
    css += kit.loop("signal", "0%,21%,48%,100%{opacity:0}32%,40%{opacity:1}", "14s ease")
    css += kit.loop("outline", "0%{stroke-dashoffset:100}20%,100%{stroke-dashoffset:0}",
                    "14s ease", "stroke-dasharray:100;")
    x0 = (width-600)//2
    for j, (name, shade) in enumerate(zip(("A · Existing", "B · Unclassified", "C · New"), (BLUE, kit.VIOLET, GOLD))):
        x = x0+200*j
        body += [kit.mid(name, x+100, 110, 24, TEXT, 500), kit.box(x+3, 137, 194, 146, PANEL, 10),
                 kit.path(f"M{x+12} 210h176", LINE, 18), kit.path(f"M{x+132} 148v122", LINE, 12),
                 kit.path(f"M{x+12} 210h176", MUTED, 1.4, 'stroke-dasharray="8 8"')]
        for dx, dy, size in [(20, 155, 44), (75, 162, 34), (149, 151, 28), (143, 228, 34), (23, 229, 83)]:
            active = dy==229
            fill = shade if active or j==0 else "#425783"
            body += [kit.box(x+dx, dy, size, 32, fill, 3, 'opacity=".28"' if active and j==1 else ''),
                     kit.path(f"M{x+dx} {dy}h{size}v32h-{size}Z", fill, 2,
                              'class="outline" pathLength="100"' if active else '')]
        if j==0:
            body.append(kit.box(x+3,137,194,146,"none",10,'stroke="#3fb2ff" stroke-width="4" class="cell"'))
        if j==1:
            body += [kit.box(x+23,229,83*.7,32,kit.VIOLET,2,'class="tree"'),
                     kit.mid("0.70",x+52,253,23,TEXT,500)]
    for j, color in enumerate([BLUE, kit.VIOLET]):
        x, y = ((32+j*618, 325) if wide else (32, 325+j*223))
        body += [kit.box(x, y, 596 if wide else 656, 194, PANEL, 16)]
        if not j:
            body += [label("Cell model · C4NN", x+24, y+43, 29, color, 500),
                     label("Area, height, context", x+24, y+89, 24),
                     label("50 inputs · 64 + 32 hidden units", x+24, y+128, 23, MUTED),
                     label("Population weight", x+24, y+168, 25, TEXT, 500)]
            body += network(x+376, y+25, 174, 145)
        else:
            body += [label("Building model · XGBoost", x+24, y+43, 29, "#bdb5ff", 500),
                     label("Shape, floors, context", x+24, y+89, 24),
                     label("Unknown use · score from 0 to 1", x+24, y+128, 23, MUTED),
                     label("Weighted residential area", x+24, y+168, 25, TEXT, 500),
                     kit.path(f"M{x+479} {y+42}v26h-43v36m43 -36h45v36m-88 0v22h-26v30m26 -30h28v30", LINE, 4),
                     kit.path(f"M{x+479} {y+42}v26h-43v58h28v30", kit.VIOLET, 4, 'class="tree"')]
            for dx, dy in [(479,42),(436,104),(524,104),(410,156),(464,156)]:
                body.append(kit.point(x+dx, y+dy, 8, color if dx!=524 else MUTED))
    x0, step, y = (510, 193, 565) if wide else (335, 92, 795)
    body += [label("Illustrative mix · 50% each", 34, y, 24, MUTED, 500)]
    for j, name in enumerate(("A", "B", "C", "Total")):
        body.append(kit.mid(name, x0+j*step, y, 25, MUTED))
    for j, (row, title, shade) in enumerate([(age,"Population by age",BLUE),(housing,"Housing signal",GOLD),(mixed,"Combined",GREEN)]):
        yy=y+49+j*57
        if j==2:
            body += [kit.box(18, yy-36, width-36, 54, "#11322f", 10, 'class="mix"')]
        body += [label(title, 34, yy, 25, TEXT, 500)]
        for col, value in enumerate([*row, sum(row)]):
            x=x0+col*step
            if col<3:
                body.append(kit.box(x-35, yy+9, 70*value/max(age+housing), 4, shade, 2, 'class="mix"' if j==2 else ''))
            body += [kit.mid(f"{value:g}", x, yy, 28, shade, 500)]
    body += ['<g class="total">', kit.lock(x0+3*step+48, y+156, GREEN), "</g>"]
    if not wide:
        body += [label("C gets (11 + 17) / 2 = 14. The total stays at 110.", 34, 1064, 27, TEXT, 500),
                 label("In the model, the housing weight varies", 34, 1114, 25, MUTED),
                 label("with the local housing market.", 34, 1150, 25, MUTED)]
    return kit.document(width,h,"Two models, one municipal total",
                        "The network weights whole cells. A building classifier helps with unknown footprints. "
                        "A half-and-half illustration preserves 110 residents.",css,body), dict(demo,combined=mixed)


def training(data, width):
    """A 10 km bin contains at least one label. The actual holdout blocks are 50 km wide."""
    wide = width == kit.WIDE
    height = 840 if wide else 1250
    body = [label("Training experiment", 34, 55, 36, TEXT, 500),
            label("Germany · 2022", width - 34, 54, 26, MUTED, 400, "end")]
    style = kit.loop("signal", "0%,34%,100%{opacity:0}11%,18%{opacity:1}", "3.8s ease")
    style += kit.loop("test", "0%,35%,100%{opacity:0}50%,76%{opacity:.9}", "8s ease")
    style += kit.loop("scan", "0%{stroke-dashoffset:18;opacity:0}12%{opacity:1}"
                      "74%,100%{stroke-dashoffset:-100;opacity:0}", "6s ease", "stroke-dasharray:14 110;")
    dx, dy, step = (42, 84, 5.7) if wide else (28, 93, 4.65)
    for code, color in [("t", BLUE), ("v", GOLD)]:
        path = "".join(f"M{x} {y}h.86v.86h-.86Z" for y, row in enumerate(data["mask"])
                       for x, flag in enumerate(row) if flag == code)
        body.append(f'<g transform="translate({dx} {dy}) scale({step})"><path d="{path}" fill="{color}"/>')
        if code == "v":
            body.append(f'<path class="test motion" d="{path}" fill="#ffe2a6"/>')
        body.append("</g>")
    x, y, w, h = data["excluded_km10"]
    body.append(f'<rect x="{dx+x*step:.1f}" y="{dy+y*step:.1f}" width="{w*step:.1f}" '
                f'height="{h*step:.1f}" fill="{kit.BACKGROUND}" stroke="{GREEN}" stroke-width="3"/>')
    # The green window is the actual rectangle excluded from both national samples.
    if wide:
        body += network(497, 101, 240, 117)
        body += [label("Floor area and use per cell", 784, 116, 28, TEXT, 500),
                 label("Two hidden layers", 784, 166, 25, MUTED),
                 label(f'{data["network"][0]} and {data["network"][1]} units · {data["epochs"]} epochs',
                       784, 211, 27, kit.PINK, 500)]
    else:
        body += network(386, 325, 250, 112)
        body += [label(f'{data["network"][0]} + {data["network"][1]} units · {data["epochs"]} epochs',
                       362, 483, 25, kit.PINK, 500)]
    for i, (name, color) in enumerate([(f'{data["train"]:,} training cells', BLUE), (f'{data["test"]:,} test cells', GOLD),
                                       ("Braunschweig excluded", GREEN)]):
        x, y = (45, 621 + i * 48) if wide else (358, 125 + i * 63)
        body += [f'<rect x="{x}" y="{y-17}" width="17" height="17" rx="3" '
                 f'fill="{color if i < 2 else "none"}" stroke="{color}" stroke-width="2"/>',
                 label(name, x + 34, y, 25)]
    x, y, span = (460, 270, 785) if wide else (32, 555, 655)
    body += [label("Model", x, y, 25, MUTED),
             label("Fit time", x + span - 326, y, 25, MUTED, 400, "end"),
             label("Cell MAE", x + span - 165, y, 25, MUTED, 400, "end"),
             label("City MAE", x + span, y, 25, MUTED, 400, "end")]
    for j, row in enumerate(data["models"]):
        yy = y + 57 + 88 * j
        name = "Neural net" if row["id"] == "C4NN" else "Trees"
        shade = [BLUE, GOLD, kit.PINK][j]
        end = x + span - 326
        length = (span - 349) * row["seconds"] / max(m["seconds"] for m in data["models"])
        body.extend([label(f'{name} · {row["features"]} inputs', x, yy, 24 if not wide else 27, TEXT, 500),
                     label(f'{row["seconds"]:.2f} s', end, yy, 25, shade, 500, "end"),
                     f'<path stroke="{shade}" stroke-opacity=".8" stroke-width="9" stroke-linecap="round" '
                     f'd="M{x+4} {yy+24}h{length:.1f}"/>',
                     f'<path class="scan motion" pathLength="100" stroke="#fff" stroke-width="5" '
                     f'stroke-linecap="round" d="M{x+4} {yy+24}h{length:.1f}"/>'])
        for col, right in [("cell_mae", x + span - 165), ("change_mae", x + span)]:
            best = row[col] == min(r[col] for r in data["models"])
            body.append(label(f"{row[col]:.2f}", right, yy + 7, 33, GREEN if best else TEXT, 500, "end"))
    body += [label("Mean absolute error in residents · lower is better", x, y + 310, 24, MUTED),
             label("Cell · 2022 count per 100 m cell in Germany", x, y + 352, 24),
             label(f'City · 2022–25 change in {data["districts"]} Braunschweig districts', x, y + 390, 24)]
    if not wide:
        body += [f'<rect x="0" y="980" width="720" height="180" fill="{PANEL}"/>']
    for j, (name, value) in enumerate([("Fit all three models", data["training_seconds"]),
                                       ("Apply to four city snapshots", data["four_years_seconds"])]):
        if wide:
            xx = x + j * 408
            body += [label(name, xx, 704, 23, MUTED), label(f"{value:.2f} s", xx, 742, 32, BLUE, 500)]
        else:
            body += [label(name, x, 1044 + j * 68, 28),
                     label(f"{value:.2f} s", x + span, 1044 + j * 68, 33, BLUE, 500, "end")]
    body += [label("Building aggregation", 460 if wide else 32, height-36, 24, MUTED),
             kit.end(f'{data["aggregation_seconds"]:.2f} s', 785 if wide else 671, height-36, 28, BLUE, 500)]
    facts = {k: v for k, v in data.items() if k not in ("mask", "regional", "illustration")}
    return kit.document(width, height, "Learning from buildings",
                        "The national test uses separate 50 km blocks. The green window is outside both samples. "
                        "A separate city check compares changes in 39 districts.", style, body), facts


def coverage(data, width):
    """Count each municipality once. The stock example is nested in the district group."""
    wide = width == kit.WIDE
    height = 784 if wide else 973
    m, n = data["municipalities"], data["local"]
    body = [label("Local data in Greater Braunschweig", 34, 55, 35, TEXT, 500)]
    if wide:
        body.append(label("31 Dec 2025", width - 34, 54, 25, MUTED, 400, "end"))
    style = kit.loop("wave", "0%,100%{opacity:0}4%,18%{opacity:1}28%{opacity:0}", "9s ease")
    style += kit.loop("flow", "to{stroke-dashoffset:-120}", "7s linear", "stroke-dasharray:1.6 18.4;")
    if n > 10 or data["stock"] != 1:
        raise ValueError("Update the district and stock layout for the new coverage")
    # Each circle is a municipality. Set the seven with district counts apart.
    x0, y0, gap = (67, 117, 30) if wide else (50, 107, 22)
    cols = 12 if wide else 11
    for i in range(m - n):
        x, y = x0 + gap * (i % cols), y0 + gap * (i // cols)
        body += [f'<circle cx="{x}" cy="{y}" r="{gap*.30:.1f}" fill="{BLUE}" opacity=".72"/>',
                 f'<circle class="wave motion" style="animation-delay:{(x-x0+y-y0)/430:.2f}s" '
                 f'cx="{x}" cy="{y}" r="{gap*.30:.1f}" fill="#b9e8ff"/>']
    # The last circle belongs to both the district and dwelling series.
    line = 467 if wide else 417
    xend = x0 + (n - 1) * gap
    for i in range(n):
        xx = x0 + i * gap
        body.append(f'<circle cx="{xx}" cy="{line}" r="{gap*.34:.1f}" fill="{GOLD}"/>')
        if i == n - 1:
            body.append(f'<circle cx="{xx}" cy="{line}" r="{gap*.54:.1f}" fill="none" stroke="{GREEN}" stroke-width="4"/>')
        body.append(f'<circle class="wave motion" style="animation-delay:{3+i*.12:.2f}s" '
                    f'cx="{xx}" cy="{line}" r="{gap*.32:.1f}" fill="#fff1cd"/>')
    x = 660 if wide else 365
    y = 131 if wide else 129
    anchors = [(x0 + gap * (cols - 1) + 18, y0 + gap * 3),
               (xend + gap * .6, line), (xend, line + gap * .55)]
    chunks = [(f"All {m} municipalities", "Finer age groups", BLUE),
              (f"{n} of these municipalities", f'{data["districts"]} district counts', GOLD),
              ("Wolfsburg", f'{data["stock_districts"]} dwelling counts', GREEN)]
    for j, (name, detail, color) in enumerate(chunks):
        xx, yy = anchors[j]
        ty = y + j * 156
        if j == 2:
            curve = f"M{xx:.1f} {yy:.1f}Q{xx:.1f} {ty+60} {xx+44} {ty+60}H{x-64}Q{x-30} {ty+60} {x-30} {ty+7}"
        else:
            curve = f"M{xx:.1f} {yy}C{x-43} {yy} {x-97} {ty+7} {x-30} {ty+7}"
        body += [f'<path d="{curve}" fill="none" stroke="{color}" stroke-width="3" opacity=".4"/>',
                 f'<path d="{curve}" fill="none" pathLength="100" stroke="{color}" stroke-width="4" '
                 f'stroke-linecap="round" class="flow motion"/>',
                 f'<circle cx="{x-30}" cy="{ty+7}" r="6" fill="{color}"/>',
                 f'<circle cx="{x-30}" cy="{ty+7}" r="19" fill="{color}" opacity="0" '
                 f'class="wave motion" style="animation-delay:{3*j}s;fill-opacity:.24"/>',
                 label(name, x, ty, 34 if wide else 30, color, 500),
                 label(detail, x, ty + 40, 27)]
    if wide:
        body += [label("One dot per municipality", 38, 413, 24, MUTED),
                 label("Previous December", x + 298, y + 156 + 40, 23, MUTED),
                 label("Previous December", x + 298, y + 312 + 40, 23, MUTED)]
    else:
        body += [label("One dot per municipality", 28, 357, 23, MUTED),
                 label("Previous December", x, y + 156 + 76, 22, MUTED),
                 label("Previous December", x, y + 312 + 76, 22, MUTED)]
    y = 566 if wide else 629
    body += [kit.box(24, y-44, width-48, height-y+19, PANEL, 15),
             label("District records", 52, y+5, 28, TEXT, 500)]
    for j, name in enumerate(data["names"]):
        xx, yy = 52 + (j % (4 if wide else 2)) * (291 if wide else 323), y+55 + 51*(j//(4 if wide else 2))
        shade = GREEN if name == "Wolfsburg" else GOLD
        body += [kit.point(xx+10, yy-8, 7, shade),
                 f'<circle class="wave motion" cx="{xx+10}" cy="{yy-8}" r="13" fill="none" stroke="{shade}" '
                 f'stroke-width="3" style="animation-delay:{3+j*.12:.2f}s"/>',
                 label(name, xx+36, yy, 26)]
    body.append(label(f"{m-n} use municipal controls without district counts.", 52, height-52, 24, MUTED))
    return kit.document(width, height, "Local data in Greater Braunschweig",
                        "All municipalities receive finer age controls. Seven have previous-year district counts. "
                        "Wolfsburg also has district dwelling counts.", style, body), data
