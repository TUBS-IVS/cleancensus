"""The stages of a run and their dependencies, read from the registry of the pipeline."""
from __future__ import annotations

from cleancensus.pipeline import REGISTRY
from tools.readme_figures import svgkit as kit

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
    picture, bar = (432, 74) if wide else (1300, 166)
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
    body.append(f'<rect y="{picture}" width="{width}" height="{bar}" fill="{kit.PANEL}"/>')
    x, y = 48.0 if wide else 36.0, picture + 46
    for i, (family, (words, color)) in enumerate(FAMILIES.items()):
        if not wide and i and i % 2 == 0:
            x, y = 36.0, y + 46
        body.append(f'<circle cx="{kit.num(x + 9)}" cy="{y - 9}" r="{7 if family == "denoise" else 9}" '
                    + (f'fill="none" stroke="{color}" stroke-width="3"/>' if family == "denoise" else f'fill="{color}"/>')
                    + kit.text(words, x + 30, y, 25))
        x = x + 30 + kit.text_width(words, 25) + 42 if wide else 370.0
    css = kit.loop("f", "0%,2%{stroke-dashoffset:100;opacity:0}4%{opacity:1}14%{stroke-dashoffset:0;opacity:1}"
                        "22%,100%{stroke-dashoffset:-100;opacity:0}", f"{kit.num(SECONDS)}s linear", "stroke-dasharray:100 100;")
    css += kit.loop("o", "0%,3%{opacity:0}6%{opacity:1}60%{opacity:.45}100%{opacity:0}", f"{kit.num(SECONDS)}s linear")
    description = "Stages of a run in the order of the work: " + ", ".join(" ".join(place[0]).lower() for place in STAGES.values())
    return (kit.document(width, picture + bar, "Stages of a run", description, css, body),
            {"stages": len(registry), "links": len(links)})


def _link(a: tuple[float, float], b: tuple[float, float], wide: bool) -> str:
    (x0, y0), (x1, y1) = a, b
    if x0 == x1 or y0 == y1:
        return f"M{x0} {y0}L{x1} {y1}"
    if wide:
        middle = kit.num((x0 + x1) / 2)
        return f"M{x0} {y0}C{middle} {y0} {middle} {y1} {x1} {y1}"
    middle = kit.num((y0 + y1) / 2)
    return f"M{x0} {y0}C{x0} {middle} {x1} {middle} {x1} {y1}"
