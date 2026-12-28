"""The stages of a run and their dependencies, read from the registry of the pipeline."""
from __future__ import annotations

from cleancensus.pipeline import REGISTRY
from tools.readme_figures import svgkit as kit
from tools.readme_figures.svgkit import box, lock, loop, mid, path, point, text

SECONDS = 12.0
FAMILIES = {"tables": ("Census tables", kit.PUBLISHED), "persons": ("Persons", kit.RESTORED), "topics": ("Topics", kit.PINK),
            "derived": ("Derived values", kit.GREEN), "checks": ("Checks", "#ffffff"), "denoise": ("Denoising", kit.VIOLET)}
# stage -> name (one or two lines), family, center in the wide figure, center in the phone figure
STAGES = {
    "merge": (("Merged", "tables"), "tables", (72, 214), (250, 62)),
    "totals": (("Totals",), "tables", (172, 214), (250, 152)),
    "ages_1km": (("Single", "ages"), "persons", (292, 134), (104, 330)),
    "topics8_1km": (("Base", "topics"), "topics", (540, 134), (104, 590)),
    "extend_1km": (("More", "topics"), "topics", (780, 134), (104, 850)),
    "denoise": (("Denoising",), "denoise", (292, 306), (404, 330)),
    "ages_100m": (("Single", "ages"), "persons", (386, 306), (404, 416)),
    "gemeinde": (("Municipal", "keys"), "persons", (472, 306), (404, 502)),
    "gender": (("Men and", "women"), "persons", (560, 306), (404, 588)),
    "topics8_100m": (("Base", "topics"), "topics", (642, 306), (404, 674)),
    "aggs": (("Age", "groups"), "persons", (722, 306), (404, 760)),
    "regiostar": (("Region", "types"), "persons", (802, 306), (404, 846)),
    "extend_100m": (("More", "topics"), "topics", (882, 306), (404, 932)),
    "tenure": (("Owners and", "renters"), "derived", (978, 306), (404, 1018)),
    "vacancy": (("Vacant", "dwellings"), "derived", (1084, 306), (404, 1104)),
    "sanity": (("Checks",), "checks", (1208, 214), (250, 1230)),
}


def _needed(registry: dict[str, tuple[str, ...]]) -> list[tuple[str, str]]:
    """Dependencies without those that follow from others."""
    def before(stage):
        return set(registry[stage]).union(*(before(dep) for dep in registry[stage]))

    return [(dep, stage) for stage, deps in registry.items() for dep in deps
            if not any(dep in before(other) for other in deps if other != dep)]


def pipeline(width: int = kit.WIDE) -> tuple[str, dict]:
    """Every stage as a dot with its name, in one lane per grid; light runs along the dependencies in the order of the work.

    A violet ring marks the stages that use the denoised counts, instead of further lines from the denoising.
    """
    registry = {s.name: s.deps for s in REGISTRY}
    if set(STAGES) != set(registry):
        raise ValueError(f"stages without a place in the figure: {sorted(set(registry) ^ set(STAGES))}")
    wide = width == kit.WIDE
    picture, bar = (710, 74) if wide else (1844, 166)
    at = {name: place[2 if wide else 3] for name, place in STAGES.items()}
    order = {name: i / len(registry) * SECONDS * 0.62 for i, name in enumerate(registry)}
    lanes = [("Squares of 1 km", (232, 36, 914, 142), (1122, 142)), ("Cells of 100 m", (232, 236, 914, 152), (1122, 268))]
    if not wide:
        lanes = [("1 km", (30, 226, 300, 942), (306, 272)), ("100 m", (346, 226, 344, 942), (666, 272))]
    body = []
    for words, (x, y, w, h), (right, line) in lanes:
        body.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="{kit.PANEL}" fill-opacity=".8"/>')
        body.append(kit.text(words, right, line, kit.SMALL, kit.MUTED, anchor="end"))
    users = [name for name, deps in registry.items() if "denoise" in deps]
    links = _needed(registry)
    for dep, name in links:
        path = _link(at[dep], at[name], wide)
        body.append(f'<path fill="none" stroke="#3a4a80" stroke-width="3" d="{path}"/>'
                    f'<path class="f motion" style="animation-delay:{kit.num(order[dep], 2)}s" pathLength="100" fill="none"'
                    f' stroke="{FAMILIES[STAGES[dep][1]][1]}" stroke-width="4" stroke-linecap="round" d="{path}"/>')
    for name, (words, family, *_) in STAGES.items():
        (x, y), color = at[name], FAMILIES[family][1]
        body.append(f'<circle class="o" style="animation-delay:{kit.num(order[name], 2)}s" cx="{x}" cy="{y}" r="27" fill="{color}"'
                    ' fill-opacity=".32"/>')
        if name in users:
            body.append(f'<circle cx="{x}" cy="{y}" r="19" fill="{kit.PANEL}" stroke="{kit.VIOLET}" stroke-width="3"/>')
        body.append(f'<circle cx="{x}" cy="{y}" r="12" fill="{kit.PANEL}" stroke="{color}" stroke-width="4"/>' if family == "denoise"
                    else f'<circle cx="{x}" cy="{y}" r="12" fill="{color}"/>')
        free = name == "totals"  # the line to the denoising passes below this dot, on the phone to the right of it
        top = y - 18 - 24 * len(words) if free or name.endswith("_1km") else y + 48
        body.append(kit.lines(words, x, top, 21, anchor="middle", spacing=1.15) if wide else
                    kit.text(" ".join(words), x - 34 if free else x + 34, y + 9, 25, anchor="end" if free else "start"))
    css, final_steps = _adjustments(wide)
    body.extend(final_steps)
    body.append(f'<rect y="{picture}" width="{width}" height="{bar}" fill="{kit.PANEL}"/>')
    x, y = 48.0 if wide else 36.0, picture + 46
    for i, (family, (words, color)) in enumerate(FAMILIES.items()):
        if not wide and i and i % 2 == 0:
            x, y = 36.0, y + 46
        body.append(f'<circle cx="{kit.num(x + 9)}" cy="{y - 9}" r="{7 if family == "denoise" else 9}" '
                    + (f'fill="none" stroke="{color}" stroke-width="3"/>' if family == "denoise" else f'fill="{color}"/>')
                    + kit.text(words, x + 30, y, 25))
        x = x + 30 + kit.text_width(words, 25) + 42 if wide else 370.0
    description = ("The 1 km and 100 m fits feed two final adjustments. Four linked tables keep residents and households "
                   "fixed per cell. Seven independent tables keep cell totals fixed while matching each square. Checks follow each step.")
    return (kit.document(width, picture + bar, "Stages of a run", description, css, body),
            {"initial_stages": len(registry), "links": len(links), "final_steps": ["ab90", "sanity", "residuals", "sanity"]})


def _link(a: tuple[float, float], b: tuple[float, float], wide: bool) -> str:
    (x0, y0), (x1, y1) = a, b
    if x0 == x1 or y0 == y1:
        return f"M{x0} {y0}L{x1} {y1}"
    if wide:
        middle = kit.num((x0 + x1) / 2)
        return f"M{x0} {y0}C{middle} {y0} {middle} {y1} {x1} {y1}"
    middle = kit.num((y0 + y1) / 2)
    return f"M{x0} {y0}C{x0} {middle} {x1} {middle} {x1} {y1}"


def _adjustments(wide: bool) -> tuple[str, list[str]]:
    """Continue the two grid lanes through the two national adjustments and their checks."""
    css = loop(
        "f",
        "0%{stroke-dashoffset:100;opacity:0}1%{opacity:1}6%{stroke-dashoffset:0;opacity:1}11%,100%{stroke-dashoffset:-100;opacity:0}",
        "16s linear",
        "stroke-dasharray:100 100;",
    )
    css += loop("o", "0%,100%{opacity:0}3%{opacity:1}12%{opacity:.42}37%{opacity:0}", "16s ease-in-out")
    body = []
    if wide:
        route = [
            "M1224 214Q1250 214 1250 246V381Q1250 420 1211 420H123Q83 420 83 460V510",
            "M83 510H555",
            "M555 510H711",
            "M711 510H1183",
        ]
        nodes = [(83, 510), (555, 510), (711, 510), (1183, 510)]
    else:
        route = [
            "M250 1244V1255Q250 1280 225 1280H99Q70 1280 70 1310V1350",
            "M70 1350V1515",
            "M70 1515V1604",
            "M70 1604V1769",
        ]
        nodes = [(70, 1350), (70, 1515), (70, 1604), (70, 1769)]
    badges = []
    for i, (d, start, dur) in enumerate(zip(route, [46, 57, 70, 75], [11, 13, 5, 14])):
        color = kit.TEXT if i % 2 == 0 else kit.PINK
        body.append(path(d, "#3a4a80", 3))
        css += loop(
            f"run{i}",
            f"0%,{start}%{{stroke-dashoffset:100;opacity:0}}{start + 1}%{{opacity:1}}{start + dur}%{{stroke-dashoffset:0;opacity:1}}{start + dur + 4}%,100%{{stroke-dashoffset:-100;opacity:0}}",
            "16s ease-in-out",
            "stroke-dasharray:100 100;",
        )
        body.append(path(d, color, 4, f'pathLength="100" class="motion run{i}"'))
        x, y = nodes[i]
        t = start + dur
        color = kit.PINK if i % 2 == 0 else "#ffffff"
        css += loop(
            f"pop{i}",
            f"0%,{t - 2}%{{opacity:0;transform:scale(.6)}}{t + 1}%{{opacity:1;transform:scale(1.15)}}{t + 9}%,100%{{opacity:0;transform:scale(1)}}",
            "16s ease-out",
            f"transform-origin:{x}px {y}px;",
        )
        badges.extend(
            [
                point(x, y, 25, color, 'fill-opacity=".10"'),
                point(x, y, 28, color, f'fill-opacity=".38" class="motion pop{i}"'),
                point(x, y, 13, color),
            ]
        )
        if i % 2:
            badges.append(path(f"M{x - 6} {y}l4 4 8 -9", kit.BACKGROUND, 2.9))
            body.append(mid("Check", x, y - 34, 23) if wide else text("Check", x + 43, y + 8, 25))
    body.extend(badges)
    if wide:
        body.append(path("M625 502l10 8 -10 8", kit.MUTED, 3))
        body.append(path("M704 413l-9 7 9 7", kit.MUTED, 3))
    else:
        body.append(path("M62 1552l8 9 8 -9", kit.MUTED, 3))
    for j, (title, lines) in enumerate(
        [
            (
                "Household mix",
                [
                    "4 linked tables, 21 categories",
                    "Within a municipality and a 1 km square",
                    "Residents and households per cell",
                ],
            ),
            ("Category balance", ["7 independent tables", "Match each 1 km category total", "Total of each 100 m cell"]),
        ]
    ):
        x = 45 + j * 628 if wide else 110
        y = 538 if wide else 1372 + j * 254
        body.append(text(title, x + 105 if wide else x, 475 if wide else y - 14, 29, kit.TEXT, 500))
        first = x + 117 if wide else x + 116
        body.extend(
            [
                text(lines[0], first, y + 28, 25, kit.PINK, 500),
                text(lines[1], first, y + 66, 23, kit.MUTED),
                lock(first + 10, y + 98, kit.GREEN),
                text(lines[2], first + 32, y + 104, 23, kit.GREEN, 500),
            ]
        )
        # Illustrate a local group of cells or within-cell balancing.
        sx, sy = x + 3, y + 15
        if not j:
            for r in range(4):
                for k in range(4):
                    v = r * 4 + k
                    left = k < (3 if r < 2 else 2)
                    color = kit.PUBLISHED if left else kit.VIOLET
                    body.append(box(sx + k * 24, sy + r * 24, 20, 20, color, 4, 'fill-opacity=".24"'))
                    if left:
                        css += loop(
                            f"grid{v}",
                            f"0%,{56 + v * 0.45:.1f}%{{opacity:0}}{60 + v * 0.45:.1f}%{{opacity:.95}}73%{{opacity:.4}}80%,100%{{opacity:0}}",
                            "16s ease-in-out",
                        )
                        body.append(box(sx + k * 24, sy + r * 24, 20, 20, kit.PUBLISHED, 4, f'class="motion grid{v}"'))
            body.append(path(f"M{sx + 70} {sy - 4}v50h-24v50", kit.TEXT, 2.5))
        else:
            for k, run in enumerate([68, 38, 53, 24]):
                body.append(box(sx, sy + k * 24, 94, 17, kit.RESTORED, 4))
                css += loop(
                    f"mix{k}",
                    f"0%,74%{{transform:scaleX({[0.55, 1.85, 0.65, 1.55][k]})}}87%,97%{{transform:scaleX(1)}}100%{{transform:scaleX({[0.55, 1.85, 0.65, 1.55][k]})}}",
                    "16s ease-in-out",
                    f"transform-origin:{sx}px 0;",
                )
                body.append(box(sx, sy + k * 24, run, 17, kit.PUBLISHED, 4, f'class="mix{k}"'))
    return css, body
