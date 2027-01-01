"""Annual estimate in the Großraum Braunschweig, with the same data in both layouts."""

from tools.readme_figures import svgkit as kit

BLUE, ORANGE = kit.PUBLISHED, kit.RESTORED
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
