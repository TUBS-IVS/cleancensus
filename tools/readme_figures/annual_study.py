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


def training(data, width):
    """A 10 km bin contains at least one label. The actual holdout blocks are 50 km wide."""
    wide = width == kit.WIDE
    height = 758 if wide else 1160
    body = [label("Learning from buildings", 34, 55, 36, TEXT, 500),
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
        body += [label("Building features in each cell", 784, 116, 28, TEXT, 500),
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
    facts = {k: v for k, v in data.items() if k not in ("mask", "regional")}
    return kit.document(width, height, "Learning from buildings",
                        "The national test uses separate 50 km blocks. The green window is outside both samples. "
                        "A separate city check compares changes in 39 districts.", style, body), facts


def coverage(data, width):
    """Count each municipality once. The stock example is nested in the district group."""
    wide = width == kit.WIDE
    height = 716 if wide else 1056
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
    top = 540 if wide else 579
    body += [f'<rect x="0" y="{top}" width="{width}" height="{height-top}" fill="{PANEL}"/>',
             label("Mean absolute error", 34, top + 55, 31, TEXT, 500),
             label("Residents per district", 34, top + 96, 25, MUTED)]
    for j, (name, key, color) in enumerate([("Before", "before", BLUE), ("After", "after", GOLD)]):
        value = data[key]
        xx = 433 if wide else 34
        yy = top + (59 + j * 66 if wide else 183 + j * 88)
        span = 485 if wide else 388
        body += [label(name, xx, yy, 27), label(f"{value:.2f}", width - 53, yy, 32, color, 500, "end"),
                 f'<rect x="{xx+115}" y="{yy-21}" rx="8" width="{span*value/data["before"]:.2f}" '
                 f'height="18" fill="{color}"/>']
    change = 100 * (1 - data["after"] / data["before"])
    if wide:
        body.append(label(f"{change:.1f}% lower", 34, top + 145, 30, GREEN, 500))
    else:
        body += [label(f"{change:.1f}% lower", 34, top + 365, 41, GREEN, 500),
                 label("Same municipal totals in both estimates", 34, top + 425, 26, MUTED)]
    return kit.document(width, height, "Local data in Greater Braunschweig",
                        "All municipalities receive finer age controls. Seven have previous-year district counts. "
                        "Wolfsburg also has district dwelling counts. The errors use equal municipal totals.",
                        style, body), data
