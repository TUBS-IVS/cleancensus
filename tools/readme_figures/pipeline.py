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
    picture, bar = (690, 74) if wide else (2110, 166)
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
    description = ("The fits of the 1 km and 100 m grids lead into three final steps. A second census table corrects the ages of the cells. Four linked household tables "
                   "adjust to the residents while residents and households per cell stay. Seven independent tables match their squares while the total of each cell stays. A check follows.")
    return (kit.document(width, picture + bar, "Stages of a run", description, css, body),
            {"initial_stages": len(registry), "links": len(links), "final_steps": [*(step[0] for step in STEPS), "Check"]})


def _link(a: tuple[float, float], b: tuple[float, float], wide: bool) -> str:
    (x0, y0), (x1, y1) = a, b
    if x0 == x1 or y0 == y1:
        return f"M{x0} {y0}L{x1} {y1}"
    if wide:
        middle = kit.num((x0 + x1) / 2)
        return f"M{x0} {y0}C{middle} {y0} {middle} {y1} {x1} {y1}"
    middle = kit.num((y0 + y1) / 2)
    return f"M{x0} {y0}C{x0} {middle} {x1} {middle} {x1} {y1}"


# The final steps: title, line on what is used, line on where, what stays, color.
STEPS = (("Second count", "11 finer age groups", "Another census table", "Residents per cell", kit.RESTORED),
         ("Household mix", "21 linked categories", "Municipality, 1 km square", "Residents, households", kit.PINK),
         ("Category balance", "7 independent tables", "Match the 1 km square", "Total of each cell", kit.PINK))


def _adjustments(wide: bool) -> tuple[str, list[str]]:
    """Continue the two grid lanes through the three final steps and their check."""
    css = loop(
        "f",
        "0%{stroke-dashoffset:100;opacity:0}1%{opacity:1}6%{stroke-dashoffset:0;opacity:1}11%,100%{stroke-dashoffset:-100;opacity:0}",
        "16s linear",
        "stroke-dasharray:100 100;",
    )
    css += loop("o", "0%,100%{opacity:0}3%{opacity:1}12%{opacity:.42}37%{opacity:0}", "16s ease-in-out")
    if wide:
        nodes = [(62, 510), (446, 510), (830, 510), (1208, 510)]
        route = ["M1224 214Q1250 214 1250 246V381Q1250 420 1211 420H102Q62 420 62 460V510"] + [f"M{a} 510H{b}" for (a, _), (b, _) in zip(nodes, nodes[1:])]
    else:
        nodes = [(70, 1350 + 232 * i) for i in range(4)]
        route = ["M250 1244V1255Q250 1280 225 1280H99Q70 1280 70 1310V1350"] + [f"M70 {a}V{b}" for (_, a), (_, b) in zip(nodes, nodes[1:])]
    body, badges = [], []
    colors = [step[-1] for step in STEPS] + ["#ffffff"]
    for i, (d, start, dur, (x, y), color) in enumerate(zip(route, (46, 60, 70, 80), (11, 8, 8, 8), nodes, colors)):
        body.append(path(d, "#3a4a80", 3))
        css += loop(
            f"run{i}",
            f"0%,{start}%{{stroke-dashoffset:100;opacity:0}}{start + 1}%{{opacity:1}}{start + dur}%{{stroke-dashoffset:0;opacity:1}}{start + dur + 4}%,100%{{stroke-dashoffset:-100;opacity:0}}",
            "16s ease-in-out",
            "stroke-dasharray:100 100;",
        )
        body.append(path(d, colors[i - 1] if i else kit.TEXT, 4, f'pathLength="100" class="motion run{i}"'))
        t = start + dur
        css += loop(
            f"pop{i}",
            f"0%,{t - 2}%{{opacity:0;transform:scale(.6)}}{t + 1}%{{opacity:1;transform:scale(1.15)}}{t + 9}%,100%{{opacity:0;transform:scale(1)}}",
            "16s ease-out",
            f"transform-origin:{x}px {y}px;",
        )
        badges += [point(x, y, 25, color, 'fill-opacity=".10"'), point(x, y, 28, color, f'fill-opacity=".38" class="motion pop{i}"'), point(x, y, 13, color)]
    x, y = nodes[-1]
    badges.append(path(f"M{x - 6} {y}l4 4 8 -9", kit.BACKGROUND, 2.9))
    badges.append(mid("Check", x, y - 34, 24) if wide else text("Check", x + 43, y + 9, 27, kit.TEXT, 500))
    body += badges
    if wide:
        body.append(path("M704 413l-9 7 9 7", kit.MUTED, 3))
    for j, (title, used, where, kept, color) in enumerate(STEPS):
        node = nodes[j]
        x, y = (node[0] - 26, 540) if wide else (110, node[1] + 22)
        body.append(text(title, node[0] + 34 if wide else x, 482 if wide else y - 12, 28, kit.TEXT, 500))
        first = x + 112
        size = 21 if wide else 24
        body += [text(used, first, y + 24, size + 1, color, 500), text(where, first, y + 57, size, kit.MUTED), lock(first + 9, y + 85, kit.GREEN), text(kept, first + 27, y + 91, size, kit.GREEN, 500)]
        extra, icon = (_count_icon, _mix_icon, _balance_icon)[j](x + 2, y + 4)
        css += extra
        body += icon
    return css, body


def _count_icon(x: float, y: float) -> tuple[str, list[str]]:
    """Two tables, the second one with finer groups, and the ages between them."""
    body = [box(x + 32 * k, y, 29, 13, kit.PUBLISHED, 3, 'fill-opacity=".6"') for k in range(3)]
    for k, (a, w) in enumerate(((0, 13), (16, 13), (32, 21), (56, 37))):
        body.append(box(x + a, y + 81, w, 13, kit.PUBLISHED, 3, 'fill-opacity=".35"'))
        body.append(box(x + a, y + 81, w, 13, kit.PUBLISHED, 3, f'class="motion fine{k}"'))
    css = "".join(loop(f"fine{k}", f"0%,{56 + 1.5 * k}%{{opacity:0}}{58 + 1.5 * k}%{{opacity:1}}{66 + 1.5 * k}%,100%{{opacity:0}}", "16s linear") for k in range(4))
    for k, (tall, before) in enumerate(((52, .6), (44, .7), (20, 1.7), (14, 2), (24, 1), (34, 1), (46, .9), (40, 1.1), (30, 1), (18, 1.3))):
        css += loop(f"age{k}", f"0%,{57 + k * .5}%{{transform:scaleY({before})}}{61 + k * .5}%,97%{{transform:none}}100%{{transform:scaleY({before})}}", "16s ease-in-out", f"transform-origin:0 {y + 74}px;")
        body.append(box(x + 9.4 * k, y + 74 - tall, 7, tall, kit.RESTORED, 2, f'class="age{k}"'))
    return css, body


def _mix_icon(x: float, y: float) -> tuple[str, list[str]]:
    """The cells of one municipality in a square."""
    css, body = "", []
    for r in range(4):
        for k in range(4):
            v, left = r * 4 + k, k < (3 if r < 2 else 2)
            body.append(box(x + k * 24, y + r * 24, 20, 20, kit.PUBLISHED if left else kit.VIOLET, 4, 'fill-opacity=".24"'))
            if left:
                css += loop(f"grid{v}", f"0%,{67 + v * 0.4:.1f}%{{opacity:0}}{70 + v * 0.4:.1f}%{{opacity:.95}}80%{{opacity:.4}}86%,100%{{opacity:0}}", "16s ease-in-out")
                body.append(box(x + k * 24, y + r * 24, 20, 20, kit.PUBLISHED, 4, f'class="motion grid{v}"'))
    return css, [*body, path(f"M{x + 70} {y - 4}v50h-24v50", kit.TEXT, 2.5)]


def _balance_icon(x: float, y: float) -> tuple[str, list[str]]:
    """The parts of four cells shift, their totals stay."""
    css, body = "", []
    for k, (run, before) in enumerate(((68, .55), (38, 1.85), (53, .65), (24, 1.55))):
        css += loop(f"mix{k}", f"0%,77%{{transform:scaleX({before})}}87%,97%{{transform:scaleX(1)}}100%{{transform:scaleX({before})}}", "16s ease-in-out", f"transform-origin:{x}px 0;")
        body += [box(x, y + k * 24, 94, 17, kit.RESTORED, 4), box(x, y + k * 24, run, 17, kit.PUBLISHED, 4, f'class="mix{k}"')]
    return css, body
