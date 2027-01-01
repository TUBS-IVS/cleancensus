"""How the annual estimate learns where people live: house by house, tested in all of Germany, and new homes against old ones drawn late."""

from cleancensus.estimation.ages import staying
from tools.readme_figures import svgkit as kit

BLUE, GOLD, GREEN, VIOLET = kit.PUBLISHED, kit.RESTORED, kit.GREEN, kit.VIOLET
TEXT, MUTED, PANEL, LINE = kit.TEXT, kit.MUTED, kit.PANEL, kit.LINE
label = kit.text

# An invented cell: outline in percent of the cell, residents, name for the legend. Nobody lives in garages and sheds.
CELL = [
    ("M8 10h20v15h-20Z", 2.6, "house"), ("M36 9h19v16h-19Z", 2.3, "house"), ("M64 11h22v14h-22Z", 2.9, "house"),
    ("M10 48h40v17h-40Z", 15.4, "flats"), ("M62 44h17v34h-17Z", 11.8, "flats"),
    ("M12 78h32v8h-32Z", 0, "garages"), ("M89 34h7v8h-7Z", 0, "shed"),
]
COUNTED = 36  # what the census of the invented cell says
GAP = "#a9b1c8"  # blocks without building data



def centre(outline):
    import re
    x, y, w, h = (float(v) for v in re.fullmatch(r"M([\d.]+) ([\d.]+)h([\d.]+)v([\d.]+)h-[\d.]+Z", outline).groups())
    return x + w / 2, y + h / 2


def houses(width):
    """A light passes the cell, every home gets its residents, and the sum is compared with the census."""
    wide, t = width == kit.WIDE, 13
    size = 470 if wide else 560
    x0, y0 = (40, 104) if wide else (80, 110)
    h = 640 if wide else 1230
    total = sum(r for _, r, _ in CELL)
    at = lambda v: v * size / 100
    css = kit.loop("scan", f"0%{{transform:translateX(0);opacity:0}}3%{{opacity:.9}}33%{{transform:translateX({size}px);opacity:.9}}36%,100%{{transform:translateX({size}px);opacity:0}}", f"{t}s linear")
    css += kit.loop("sum", "0%,38%{opacity:.15}46%,94%{opacity:1}100%{opacity:.15}", f"{t}s ease")
    css += kit.loop("census", "0%,50%{opacity:.15}57%,94%{opacity:1}100%{opacity:.15}", f"{t}s ease")
    css += kit.loop("back", "0%,62%{stroke-dashoffset:100;opacity:0}64%{opacity:1}80%{stroke-dashoffset:0;opacity:1}88%,100%{stroke-dashoffset:0;opacity:0}", f"{t}s ease-in-out", "stroke-dasharray:100;")
    body = [label("One number per house", 36, 58, 36, TEXT, 500)]
    if wide:
        body.append(kit.end("The census only knows the sum", width - 36, 57, 26, MUTED, 400))
    body += [f'<g transform="translate({x0} {y0})">', kit.box(0, 0, size, size, PANEL, 14, f'stroke="{LINE}" stroke-width="2"'),
             kit.path(f"M0 {at(33)}H{size}M{at(57)} {at(33)}V{size}", "#1a2547", 20)]
    for i, (outline, residents, _) in enumerate(CELL):
        cx, cy = centre(outline)
        begin = 3 + 30 * cx / 100
        color = GOLD if residents else "#56658f"
        css += kit.loop(f"h{i}", f"0%,{begin:.1f}%{{fill-opacity:.12}}{begin + 4:.1f}%,94%{{fill-opacity:{.85 if residents else .4}}}100%{{fill-opacity:.12}}", f"{t}s ease")
        css += kit.loop(f"n{i}", f"0%,{begin + 1:.1f}%{{opacity:0}}{begin + 5:.1f}%,94%{{opacity:1}}100%{{opacity:0}}", f"{t}s ease")
        body += [f'<path d="{outline}" transform="scale({size / 100})" class="h{i}" fill="{color}" stroke="{color}" stroke-width=".5"/>',
                 f'<g class="n{i}">{kit.mid(f"{residents:g}", at(cx), at(cy) + 9, 27, kit.BACKGROUND if residents else TEXT)}</g>']
    body += [f'<rect class="scan motion" x="-1.5" y="0" width="3" height="{size}" fill="#fff"/>', "</g>"]
    x, y = (590, 150) if wide else (80, 740)
    right = width - (40 if wide else 80)
    body += [f'<g class="sum">{label("All houses of the cell", x, y, 27, MUTED)}{kit.end(f"{total:.0f}", right, y + 12, 66, GOLD)}</g>',
             f'<g class="census">{label("Census, 15 May 2022", x, y + 96, 27, MUTED)}{kit.end(str(COUNTED), right, y + 108, 66, BLUE)}</g>', kit.path(f"M{x} {y + 142}H{right}", LINE, 2)]
    for i, (outline, residents, _) in enumerate(CELL):  # the difference goes back to every home
        if residents:
            cx, cy = x0 + at(centre(outline)[0]), y0 + at(centre(outline)[1])
            start = f"M{x - 14} {y + 88}C{x - 70} {y + 88} {cx + 60:.0f} {cy:.0f} {cx + 26:.0f} {cy:.0f}" if wide else f"M{x - 12} {y + 88}C{x - 64} {y + 40} {x - 60} {cy + 120:.0f} {cx - 30:.0f} {cy + 8:.0f}"
            body.append(f'<path d="{start}" pathLength="100" class="back motion" style="animation-delay:{i * .09:.2f}s" fill="none" stroke="{GREEN}" stroke-width="2.5" stroke-linecap="round"/>')
    notes = ["The difference goes back to every house.", "After 4.8 million cells, the network knows", "what a house, a block or a garage means", "for the number of residents."]
    body += [label(s, x, y + 196 + 36 * i, 27, GREEN if i == 0 else TEXT) for i, s in enumerate(notes)]
    y += 372
    body += [kit.box(x, y - 20, 22, 22, GOLD, 4), label("homes", x + 34, y, 26), kit.box(x + 150, y - 20, 22, 22, "#56658f", 4), label("garages and sheds: always 0", x + 184, y, 26),
             label("Invented example", x, y + 48, 25, MUTED)]
    return kit.document(width, h, "One number per house", "An invented cell with seven buildings. A network gives every house its residents. Their sum is compared with the census, "
                        "and the difference teaches the network. Garages and sheds always get zero.", css, body), dict(example_residents=round(total, 1), example_census=COUNTED)


def outline(rings, size):
    return "".join("M" + "L".join(f"{kit.num(u * size)} {kit.num(v * size)}" for u, v in ring) + "Z" for ring in rings)


def late(data, width):
    """Two real quarters. In both, new outlines appear on the map. In one of them the census had counted the people already."""
    wide, t = width == kit.WIDE, 12
    size = 430 if wide else 500
    h = 850 if wide else 1750
    css = kit.loop("draw", "0%,22%{stroke-dashoffset:100;fill-opacity:0}40%{stroke-dashoffset:0;fill-opacity:0}50%,94%{stroke-dashoffset:0;fill-opacity:.85}100%{stroke-dashoffset:100;fill-opacity:0}", f"{t}s ease", "stroke-dasharray:100;")
    css += kit.loop("later", "0%,40%{opacity:.15}50%,94%{opacity:1}100%{opacity:.15}", f"{t}s ease")
    css += kit.loop("verdict", "0%,58%{opacity:0;transform:translateY(10px)}66%,94%{opacity:1;transform:none}100%{opacity:0}", f"{t}s ease")
    title = ["New homes, or old ones drawn late?"] if wide else ["New homes,", "or old ones drawn late?"]
    body = [label(s, 36, 58 + 44 * i, 36, TEXT, 500) for i, s in enumerate(title)]
    places = [("late", "Fallersleben", VIOLET, ["The census had counted", "most of them already."]), ("quarter", "Rautheim", GOLD, ["New homes for", "new residents."])]
    for i, (key, name, color, verdict) in enumerate(places):
        d = data[key]
        x, y = ((36 + 640 * i) if wide else 110, 96 if wide else 140 + 800 * i)
        numbers = [("Census 2022", d["census"], BLUE, ""), ("Homes on the map of 2023", d["map2022"], TEXT, ""), ("Homes on the map of 2026", d["map2025"], color, "later")]
        body += [f'<g transform="translate({x} {y})" clip-path="url(#panel)">', kit.box(0, 0, size, size, PANEL, 14), f'<path d="{outline(d["old"], size)}" fill="{BLUE}" fill-opacity=".5"/>']
        for j, ring in enumerate(d["added"]):
            body.append(f'<path class="draw" pathLength="100" style="animation-delay:{j * 1.2 / len(d["added"]):.2f}s" d="{outline([ring], size)}" fill="{color}" stroke="{color}" stroke-width="1.8"/>')
        body += ["</g>", label(name, x + 14, y + 36, 27, TEXT, 500)]
        bottom = y + size
        right = x + (560 if wide else size)
        for j, (text, value, tone, motion) in enumerate(numbers):
            line = bottom + 46 + 46 * j
            body.append(f'<g class="{motion}">{label(text, x, line, 26, MUTED)}{kit.end(f"{value:,}", right, line + 4, 38, tone)}</g>')
        body.append(f'<g class="verdict">{"".join(label(s, x, bottom + 200 + 34 * j, 28, color if color == GOLD else "#bdb5ff", 500) for j, s in enumerate(verdict))}</g>')
    body.append(label("Residents. Outlines: OpenStreetMap contributors", 36, h - 24, 24, MUTED))
    shown = {key: {k: data[key][k] for k in ("census", "map2022", "map2025")} for key, *_ in places}
    return kit.document(width, h, "New homes, or old ones drawn late?", "Two quarters with many new outlines on the map of 2026. In Fallersleben the census of 2022 had already counted more people than the "
                        "older map explains, so these homes are old. In Rautheim census and older map agree, so the added homes are new.", css, body,
                        defs=f'<clipPath id="panel"><rect width="{size}" height="{size}" rx="14"/></clipPath>'), shown


def tested(data, width):
    """Five rounds over Germany. In each one a fifth of the country is estimated by a network that has not seen it."""
    wide, t = width == kit.WIDE, 18
    step, dx, dy = (6.6, 30, 92) if wide else (7.2, 130, 100)
    blocks = [(x, y, f) for x, y, f in data["blocks"]]
    west, north = min(b[0] for b in blocks), max(b[1] for b in blocks)
    height = (north - min(b[1] for b in blocks) + 1) * step
    h = max(dy + height + 40, 760) if wide else dy + height + 860
    css = ""
    body = [label("Tested where it has never been", 36, 58, 36, TEXT, 500)]
    if wide:
        body.append(kit.end("Error per square kilometre, percent of the residents", width - 36, 57, 25, MUTED, 400))
    shape = lambda k: "".join(f"M{x - west} {north - y}h.86v.86h-.86Z" for x, y, f in blocks if k is None or f == k)
    layer = lambda d, fill, attr="": f'<g transform="translate({dx} {dy}) scale({step})"><path d="{d}" fill="{fill}" {attr}/></g>'
    body.append(layer(shape(None), BLUE, 'opacity=".5"'))
    body.append(layer("".join(f"M{x - west} {north - y}h.86v.86h-.86Z" for x, y in data["gaps"]), GAP))
    for k in range(5):
        a, b = 2 + 13 * k, 15 + 13 * k
        css += kit.loop(f"r{k}", f"0%,{a}%{{opacity:0}}{a + 1.5}%,{b - 1}%{{opacity:1}}{b}%,100%{{opacity:0}}", f"{t}s linear")
        body.append(f'<g class="r{k}{"" if k == 0 else " motion"}">' + layer(shape(k), GOLD) + "</g>")
    css += kit.loop("all", "0%,68%{opacity:0}72%,97%{opacity:1}100%{opacity:0}", f"{t}s linear")
    body.append('<g class="all motion">' + layer(shape(None), GREEN) + "</g>")
    x, y = (560, 140) if wide else (60, dy + height + 62)
    right = width - (36 if wide else 60)
    for k in range(5):
        cx = x + 26 + 62 * k
        body += [kit.point(cx, y, 24, PANEL, f'stroke="{LINE}" stroke-width="2"'), f'<g class="r{k}{"" if k == 0 else " motion"}">{kit.point(cx, y, 24, GOLD)}</g>', kit.mid(str(k + 1), cx, y + 9, 26, TEXT)]
    body += [kit.box(x + 332, y - 24, right - x - 332, 48, PANEL, 24, f'stroke="{LINE}" stroke-width="2"'),
             f'<g class="all motion">{kit.box(x + 332, y - 24, right - x - 332, 48, "#1f5c38", 24)}</g>', kit.mid("then: all of Germany", (x + 332 + right) / 2, y + 9, 25, TEXT),
             kit.box(x, y + 52, 20, 20, BLUE, 3, 'opacity=".6"'), label("learns", x + 30, y + 70, 25), kit.box(x + 128, y + 52, 20, 20, GOLD, 3), label("is tested", x + 158, y + 70, 25),
             kit.box(x + 318, y + 52, 20, 20, GAP, 3), label("no map data", x + 348, y + 70, 25)]
    top = y + 140
    largest = max(row[3] for row in data["types"])
    gap = 56 if wide else 84
    for j, (name, _, _, before, now) in enumerate(data["types"]):
        line = top + gap * j
        css += kit.loop(f"b{j}", f"0%,{3 + 2 * j}%{{transform:scaleX({before / now:.4f})}}{16 + 3 * j}%,97%{{transform:scaleX(1)}}100%{{transform:scaleX({before / now:.4f})}}", f"{t}s ease", "transform-origin:0 0;")
        strong = name == "Germany"
        start = x + 318 if wide else x
        low = line if wide else line + 20
        scale = (right - start - 150) / largest
        body += [label(name, x, line + (9 if wide else 0), 25, TEXT, 500 if strong else 400),
                 kit.box(start, low - 9, scale * before, 20, GOLD, 4, 'opacity=".28"'),
                 f'<g transform="translate({kit.num(start)} {low - 9})"><rect class="b{j}" width="{kit.num(scale * now)}" height="20" rx="4" fill="{GREEN if strong else BLUE}"/></g>',
                 kit.end(f"{before:.1f}", right - 74, low + 10, 25, GOLD, 400), kit.end(f"{now:.1f}", right, low + 11, 30, GREEN if strong else BLUE)]
    foot = top + gap * len(data["types"]) + (14 if wide else 20)
    body += [kit.box(x, foot - 18, 20, 20, GOLD, 3, 'opacity=".5"'), label("one number per cell, as before", x + 30, foot, 24, MUTED),
             *([kit.box(x + 380, foot - 18, 20, 20, BLUE, 3), label("one number per house", x + 410, foot, 24, MUTED)] if wide else
               [kit.box(x, foot + 20, 20, 20, BLUE, 3), label("one number per house", x + 30, foot + 38, 24, MUTED)])]
    germany = data["types"][-1]
    return kit.document(width, h, "Tested where it has never been", f"Five rounds over random blocks of 10 km. The error per square kilometre falls from {germany[3]} to {germany[4]} percent of the residents, "
                        "in every kind of place. Afterwards the final networks learn from all of them. A small area in the Harz is grey, because its buildings are missing in the data.", css, body), dict(types=data["types"], cells=data["cells"])


def change(data, width):
    """Residents of 2022 fade, and what the region gained and lost until the end of 2025 remains."""
    wide, t, seen = width == kit.WIDE, 12, 4
    step = 5.4 if wide else 6.6
    squares = data["squares"]
    west, north = min(s[0] for s in squares), max(s[1] for s in squares)
    tall, across = (north - min(s[1] for s in squares) + 1) * step, (max(s[0] for s in squares) - west + 1) * step
    dx, dy = (40, 96) if wide else ((width - across) / 2, 104)
    h = dy + tall + 34 if wide else dy + tall + 770
    css = kit.loop("old", "0%,30%{opacity:1}40%,92%{opacity:.14}100%{opacity:1}", f"{t}s ease") + kit.loop("moves", "0%,34%{opacity:0}48%,92%{opacity:1}100%{opacity:0}", f"{t}s ease")
    cell = lambda e, n, color, o: f'<rect x="{e - west}" y="{north - n}" width=".9" height=".9" fill="{color}" fill-opacity="{o:.2f}"/>'
    stock = "".join(cell(e, n, BLUE, min(1, .14 + (a / 4000) ** .5)) for e, n, a, _ in squares if a >= 1)
    up = [(e, n, b - a) for e, n, a, b in squares if b - a >= seen]
    down = [(e, n, a - b) for e, n, a, b in squares if a - b >= seen]
    tones = "".join(cell(e, n, color, min(1, .25 + v / 90)) for group, color in ((down, VIOLET), (up, GOLD)) for e, n, v in group)
    body = [label("Where the region grows and shrinks", 36, 58, 36, TEXT, 500)]
    if wide:
        body.append(kit.end("15 May 2022 to 31 December 2025", width - 36, 57, 26, MUTED, 400))
    body.append(f'<g transform="translate({kit.num(dx)} {dy}) scale({step})"><g class="old" opacity=".14">{stock}</g><g class="moves">{tones}</g></g>')
    x, y = (dx + across + 70, 150) if wide else (60, dy + tall + 56)
    right = width - (40 if wide else 60)
    rows = [("Residents in the census", f'{data["residents"][0]:,}', BLUE, None), ("Residents at the end of 2025", f'{data["residents"][1]:,}', TEXT, None), None,
            (f"Squares that gain {seen} or more", f"{len(up):,}", GOLD, GOLD), (f"Squares that lose {seen} or more", f"{len(down):,}", "#bdb5ff", VIOLET)]
    for row in rows:
        if row is None:
            body.append(kit.path(f"M{x} {y - 24}H{right}", LINE, 2))
            y += 34
            continue
        name, value, color, key = row
        body += [*([kit.box(x, y - 20, 22, 22, key, 4)] if key else []), label(name, x + (36 if key else 0), y, 26, MUTED if key is None else TEXT), kit.end(value, right, y + 4, 38, color)]
        y += 60
    y += 14
    for s in kit.wrap("Greater Braunschweig, 113 municipalities. Their totals are official. Within them, new homes, ages and earlier district counts shape the picture.", 25, right - x):
        body.append(label(s, x, y, 25, MUTED))
        y += 34
    y += 30
    body.append(label("Official change of a municipality, largest values", x, y, 26, TEXT, 500))
    half = len(data["towns"]) // 2
    for i, (name, value) in enumerate(data["towns"]):
        # the gains on the left and the losses on the right, or one below the other on a phone
        left = x + (right - x) / 2 + 24 if wide and i >= half else x
        end, row = (x + (right - x) / 2 - 24 if wide and i < half else right), (i % half if wide else i)
        body += [label(name, left, y + 48 + 38 * row, 25, MUTED), kit.end(f"{'+' if value > 0 else '\u2212'}{abs(value):,}", end, y + 48 + 38 * row, 27, GOLD if value > 0 else "#bdb5ff", 500)]
    return kit.document(width, h, "Where the region grows and shrinks", f"Map of Greater Braunschweig in squares of 1 km. {len(up)} squares gain and {len(down)} squares lose at least {seen} residents between "
                        "the census of 2022 and the end of 2025.", css, body), dict(residents=data["residents"], gain=len(up), lose=len(down), towns=data["towns"])


def districts(data, width):
    """Dots start on the line of no change and settle where the estimate puts them."""
    wide, t, limit = width == kit.WIDE, 10, 420
    size = 560 if wide else 560
    x0, y0 = (100, 100) if wide else (110, 150)
    h = 730 if wide else 1310
    beyond = sum(max(abs(v) for v in p) > limit for p in data["points"])
    at = lambda v: size / 2 + max(-limit, min(limit, v)) * size / 2 / limit
    kept, carried, after = (data["errors"][guess] for guess in ("census", "register", "estimate"))
    css = f"@keyframes settle{{0%,12%{{transform:translateY(var(--d))}}38%,92%{{transform:none}}100%{{transform:translateY(var(--d))}}}}.settle{{animation:settle {t}s ease-in-out infinite both}}"
    css += kit.loop("bar", f"0%,12%{{transform:scaleX({kept / after:.3f})}}38%,92%{{transform:none}}100%{{transform:scaleX({kept / after:.3f})}}", f"{t}s ease-in-out", "transform-origin:0 0;")
    body = [label("Is the change right?", 36, 58, 36, TEXT, 500)]
    sub = f'{len(data["points"])} districts of five municipalities'
    body.append(kit.end(sub, width - 36, 57, 26, MUTED, 400) if wide else label(sub, 36, 104, 26, MUTED))
    body += [f'<g transform="translate({x0} {y0})">', kit.box(0, 0, size, size, PANEL, 14), kit.path(f"M0 {size / 2}H{size}M{size / 2} 0V{size}", LINE, 2),
             kit.path(f"M14 {size - 14}L{size - 14} 14", GREEN, 3, 'stroke-dasharray="10 9" opacity=".8"'), kit.end("exact", size - 74, 50, 25, GREEN, 400)]
    for i, (register, guess) in enumerate(data["points"]):
        y = size - at(guess)
        body.append(f'<circle class="settle" style="--d:{size / 2 - y:.1f}px;animation-delay:{(i % 17) * .03:.2f}s" cx="{at(register):.1f}" cy="{y:.1f}" r="7" fill="{BLUE}" fill-opacity=".72"/>')
    body += ["</g>", kit.mid("Change in the registers", x0 + size / 2, y0 + size + 40, 25, MUTED, 400),
             f'<g transform="translate({x0 - 24} {y0 + size / 2}) rotate(-90)">{kit.mid("Estimated change", 0, 0, 25, MUTED, 400)}</g>']
    x, y, right = (740, 190, width - 40) if wide else (60, y0 + size + 110, width - 60)
    scale = (right - x) / 62
    body.append(label("Average error per district, residents", x, y, 27, TEXT, 500))
    for i, (name, error, color) in enumerate((("census shares kept", kept, GOLD), ("registers of 2024 kept", carried, MUTED), ("annual estimate", after, BLUE))):
        top, moves = y + 68 + 92 * i, 'class="bar" ' if color == BLUE else ""
        body += [label(name, x, top, 26, MUTED), kit.end(f"{error:.1f}", right, top + 10, 54, color),
                 f'<g transform="translate({x} {top + 24})"><rect {moves}width="{scale * error:.1f}" height="14" rx="7" fill="{color}"/></g>']
    note = "The estimate knows the registers up to 2024, not those of 2025. The last two bars do not differ clearly."
    note += f" {beyond} districts changed by more than {limit} and are drawn at the edge." if beyond else ""
    for i, s in enumerate(kit.wrap(note, 25, right - x)):
        body.append(label(s, x, y + 346 + 34 * i, 25, MUTED))
    return kit.document(width, h, "Is the change right?", f"Each dot is a district. Without an update all dots lie on the horizontal line. With the estimate they move towards the dashed line of an exact result. The average error falls from {kept:.1f} to {after:.1f} residents. The registers of 2024 kept unchanged reach {carried:.1f}.", css, body), dict(errors=dict(census=kept, register=carried, estimate=after), districts=len(data["points"]))


def ages(data, width):
    """The age pyramid of the census slides into the one of the end of 2025."""
    wide, t, row = width == kit.WIDE, 10, 27
    half, top, mid = (400, 116, 470) if wide else (290, 166, 360)
    h = 700 if wide else 1080
    old, new = data["2022"], data["2025"]
    scale = half / max(max(d[s]) for d in (old, new) for s in "MF")
    css, body = "", [label("Three and a half years later", 36, 58, 36, TEXT, 500)]
    sub = "Residents of private households by age"
    body.append(kit.end(sub, width - 36, 57, 26, MUTED, 400) if wide else label(sub, 36, 104, 26, MUTED))
    body += [kit.end("Men", mid - 50, top - 12, 25, BLUE), label("Women", mid + 50, top - 12, 25, kit.PINK, 500)]
    for i in range(20):
        y = top + (19 - i) * row
        if i % 2 == 0:
            body.append(kit.mid(f"{i * 5}", mid, y + 19, 22, MUTED, 400))
        for sex, sign, color in (("M", -1, BLUE), ("F", 1, kit.PINK)):
            a, b = old[sex][i] * scale, new[sex][i] * scale
            start = mid + sign * 30
            css += f"@keyframes a{sex}{i}{{0%,14%,100%{{transform:scaleX({a / b:.4f})}}44%,90%{{transform:none}}}}.a{sex}{i}{{transform-origin:{start}px 0;animation:a{sex}{i} {t}s ease-in-out infinite both}}"
            body += [kit.box(start - b if sign < 0 else start, y, b, row - 5, color, 3, f'class="a{sex}{i}" fill-opacity=".8"'), kit.path(f"M{start + sign * a:.1f} {y}v{row - 5}", TEXT, 2.4, 'opacity=".85"')]
    total = lambda d: sum(d["M"]) + sum(d["F"])
    from65 = lambda d: sum(d["M"][13:]) + sum(d["F"][13:])
    x, y, right = (960, 180, width - 40) if wide else (60, top + 20 * row + 70, width - 60)
    for name, f in (("All ages", total), ("From 65", from65)):
        body += [label(name, x, y, 27, MUTED), kit.end(f"{f(new):,.0f}", right, y + 4, 38, TEXT), kit.end(f"2022: {f(old):,.0f}", right, y + 40, 25, MUTED, 400)]
        y += 116 if wide else 104
    body += [kit.path(f"M{x + 6} {y}v24", TEXT, 3), label("15 May 2022", x + 26, y + 21, 25), kit.box(x, y + 44, 14, 24, BLUE, 3), label("31 December 2025", x + 26, y + 65, 25)]
    return kit.document(width, h, "Three and a half years later", f"Age pyramid of the residents of private households in Greater Braunschweig, moving from the census to the end of 2025. From 65 years on there are {from65(new):,.0f} instead of {from65(old):,.0f} residents.", css, body), dict(total=[round(total(old)), round(total(new))], from65=[round(from65(old)), round(from65(new))])


def students(data, width):
    """Young people of six districts: in the census, grown older in place, and with others who take their place."""
    wide, t = width == kit.WIDE, 14
    grey = "#7d8bb5"
    x, top, row = (36, 196, 72) if wide else (60, 312, 104)
    start = 330 if wide else x
    scale = (430 if wide else width - 2 * x - 90) / 20
    css, body = "", [label(s, 36, 58 + 44 * i, 36, TEXT, 500) for i, s in enumerate(["Students move out, students move in"] if wide else ["Students move out,", "students move in"])]
    sub = "Residents aged 18 to 24, percent"
    body.append(kit.end(sub, width - 36, 57, 26, MUTED, 400) if wide else label(sub, 36, 148, 26, MUTED))
    css += kit.loop("p1", "0%,22%{opacity:1}28%,97%{opacity:0}100%{opacity:1}", f"{t}s linear")
    css += kit.loop("p2", "0%,28%{opacity:0}34%,50%{opacity:1}56%,100%{opacity:0}", f"{t}s linear")
    css += kit.loop("p3", "0%,62%{opacity:0}68%,95%{opacity:1}99%,100%{opacity:0}", f"{t}s linear")
    line = 124 if wide else 212
    for name, color, content in (("p1 motion", BLUE, "15 May 2022: the census"), ("p2 motion", grey, "End of 2025, if everybody only grew older"),
                                 ("p3", GOLD, "End of 2025, people move and others take their place")):
        pieces = [content] if wide else kit.wrap(content, 28, width - 2 * x)
        body.append(f'<g class="{name}">{"".join(label(s, x, line + 36 * i, 28, color, 500) for i, s in enumerate(pieces))}</g>')
    for i, (name, census, aged, estimate, register) in enumerate(data["quarters"]):
        y = top + row * i
        low = y - 20 if wide else y + 18
        css += kit.loop(f"s{i}", f"0%,22%{{transform:scaleX({census / estimate:.4f});fill:{BLUE}}}36%,50%{{transform:scaleX({aged / estimate:.4f});fill:{grey}}}"
                        f"66%,95%{{transform:none;fill:{GOLD}}}100%{{transform:scaleX({census / estimate:.4f});fill:{BLUE}}}", f"{t}s ease-in-out", "transform-origin:0 0;")
        body += [label(name, x, y + (7 if wide else 0), 26, TEXT), kit.box(start, low, scale * 20, 32, PANEL, 6),
                 f'<g transform="translate({start} {low})"><rect class="s{i}" width="{kit.num(scale * estimate)}" height="32" rx="6" fill="{GOLD}"/></g>',
                 f'<g class="p3">{kit.path(f"M{kit.num(start + scale * register)} {low - 7}v46", GREEN, 4)}</g>']
        for phase, value, color in (("p1 motion", census, BLUE), ("p2 motion", aged, grey), ("p3", estimate, GOLD)):
            body.append(f'<g class="{phase}">{kit.end(f"{value:.1f}", start + scale * 20 + 74, low + 26, 30, color)}</g>')
    foot = top + row * 6 + (4 if wide else 20)
    body += [kit.path(f"M{x + 4} {foot - 22}v28", GREEN, 4), label("register, end of 2025" if wide else "register at the end of 2025", x + 20, foot, 25, MUTED)]

    # How much of every age is replaced by others of the same age.
    gone = 1 - staying(3)
    left, base, across, tall = (900, 372, 330, 176) if wide else (x, foot + 346, width - 2 * x, 220)
    at = lambda age, share: f"{kit.num(left + across * age / 90)} {kit.num(base - tall * share)}"
    curve = "L".join(at(edge, gone[a]) for a in range(90) for edge in (a, a + 1))
    heading = ["Replaced since the census,", "by age, percent"] if wide else ["Replaced since the census, by age, percent"]
    css += kit.loop("curve", "0%,52%{stroke-dashoffset:100}66%,95%{stroke-dashoffset:0}100%{stroke-dashoffset:100}", f"{t}s ease-in-out", "stroke-dasharray:100;")
    body += [label(s, left, base - tall - (62 if wide else 40) + 32 * i, 26, TEXT, 500) for i, s in enumerate(heading)]
    body += [kit.path(f"M{left} {base}h{across}", LINE, 2), f'<path d="M{at(0, 0)}L{curve}L{at(90, 0)}Z" fill="{GOLD}" fill-opacity=".14"/>',
             f'<path class="curve" pathLength="100" d="M{curve}" fill="none" stroke="{GOLD}" stroke-width="4" stroke-linejoin="round"/>']
    body += [kit.mid(str(a), left + across * a / 90, base + 32, 23, MUTED, 400) for a in (20, 40, 60, 80)]
    low, high = round(100 * float(gone[60])), round(100 * float(gone[22]))
    body += [label(str(high), left + across * 31 / 90, base - tall + 22, 27, GOLD, 500), label(str(low), left + across * 58 / 90, base - tall * low / 100 - 14, 27, GOLD, 500)]
    y = base + (104 if wide else 120)
    right = width - (36 if wide else x)
    body += [label(s, left, y + 32 * i, 26, TEXT, 500) for i, s in enumerate(kit.wrap(f"Error of the age shares, {data['districts']} districts, points", 26, right - left, 500))]
    y += 32 * len(kit.wrap(f"Error of the age shares, {data['districts']} districts, points", 26, right - left, 500)) + 14
    for name, key, color in (("only grown older", "aged", grey), ("with people who move", "estimate", GOLD)):
        body += [label(name, left, y, 25, MUTED), kit.end(f"{data['error'][key]:.1f}", right, y + 4, 36, color)]
        y += 46
    note = "In Braunschweig, the register of 2024 by district and age is part of the estimate. The register of 2025 is not."
    note = [note] if wide else kit.wrap(note, 24, width - 2 * x)
    h = 700 if wide else y + 30 + 32 * len(note)
    body += [label(s, 36 if wide else x, (h - 24 if wide else y + 14) + 32 * i, 24, MUTED) for i, s in enumerate(note)]
    first = data["quarters"][0]
    return kit.document(width, h, "Students move out, students move in", f"Share of residents aged 18 to 24 in six districts of Braunschweig. In {first[0]} the census has {first[1]} percent. If everybody only "
                        f"grew older, {first[2]} percent would be left at the end of 2025. With people who move and are replaced it is {first[3]} percent, and the register has {first[4]}.", css, body), dict(
                            quarters=data["quarters"], districts=data["districts"], error=data["error"], replaced=[high, low])
