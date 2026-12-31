"""The test of the finished grid with a synthetic population."""
from __future__ import annotations

from tools.readme_figures import svgkit as kit
from tools.readme_figures.svgkit import box, document, end, loop, num, path, text

SECONDS = 13.0


def population(data: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """Ten conditions are ticked off one after another, then the three errors shrink."""
    data = data["population"]
    wide = width == kit.WIDE
    percent = lambda second: num(100 * second / SECONDS, 2) + "%"
    title = "Tested with a synthetic population"
    people = f"{data['residents']:,} people in {data['households']:,} households"
    body = [text(title, 36, 55, 36 if wide else 34, kit.TEXT, 500),
            kit.lines((f"Greater Braunschweig  /  {people}, placed by PopulationSim",) if wide else ("Greater Braunschweig, placed by PopulationSim", people), 36, 98, 25 if wide else 24, kit.MUTED)]
    css = loop("tick", f"0%{{stroke-dashoffset:100;opacity:0}}1%{{opacity:1}}{percent(.45)}{{stroke-dashoffset:0;opacity:1}}{percent(8.2)}{{stroke-dashoffset:0;opacity:1}}{percent(8.7)},100%{{stroke-dashoffset:0;opacity:0}}",
               f"{num(SECONDS)}s ease-out", "stroke-dasharray:100 100;")
    css += loop("glow", f"0%{{opacity:0}}{percent(.3)}{{opacity:.55}}{percent(1.3)},100%{{opacity:0}}", f"{num(SECONDS)}s linear", "opacity:0;")
    w = (width - 100) / 2 if wide else width - 72
    x0, y0, step = 36, 132 if wide else 160, 45
    high = 112 + step * len(data["conditions"])
    body += [box(x0, y0, w, high, kit.PANEL, 18), text("Ten conditions, fixed before the run", x0 + 24, y0 + 46, 27, kit.TEXT, 500)]
    for i, (words,) in enumerate(data["conditions"]):
        y = y0 + 98 + i * step
        delay = f'style="animation-delay:{num(1 + i * .32, 2)}s"'
        body += [box(x0 + 24, y - 15, 30, 30, "#1b2750", 8), f'<rect x="{x0 + 24}" y="{y - 15}" width="30" height="30" rx="8" fill="{kit.GREEN}" class="glow motion" {delay}/>',
                 path(f"M{x0 + 31} {y}l6 7l12 -15", kit.GREEN, 5, f'pathLength="100" class="tick" {delay}'), text(words, x0 + 72, y + 9, 25, kit.TEXT)]
    # Three errors against the published numbers.
    x1, y1 = (x0 + w + 28, y0) if wide else (x0, y0 + high + 24)
    tall = high
    body += [box(x1, y1, w, tall, kit.PANEL, 18), text("Error against the census", x1 + 24, y1 + 46, 27, kit.TEXT, 500)]
    entries = ((kit.MUTED, "Base grid"), (kit.RESTORED, "CleanCensus 2022"))
    at = x1 + 24
    for color, words in entries:
        body += [box(at, y1 + 70, 22, 17, color, 4), text(words, at + 32, y1 + 86, 23, kit.MUTED)]
        at += 64 + kit.text_width(words, 23)
    run = w - 48
    for i, (name, unit, before, after) in enumerate(data["errors"]):
        y = y1 + 150 + i * 122
        share = after / before
        change = f"−{100 * (1 - share):.1f}%"
        css += loop(f"e{i}", f"0%,{percent(4.6 + i * .5)}{{transform:scaleX({num(1 / share, 4)});animation-timing-function:cubic-bezier(.4,.05,.3,1)}}{percent(6 + i * .5)},95%{{transform:none}}100%{{transform:scaleX({num(1 / share, 4)})}}",
                    f"{num(SECONDS)}s linear", f"transform-origin:{num(x1 + 24)}px 0;")
        css += loop(f"c{i}", f"0%,{percent(5.6 + i * .5)}{{opacity:0}}{percent(6.1 + i * .5)},95%{{opacity:1}}100%{{opacity:0}}", f"{num(SECONDS)}s linear")
        shown = (lambda v: f"{v:,}") if isinstance(before, int) else (lambda v: f"{v:.2f}")
        body += [text(name, x1 + 24, y, 26, kit.TEXT, 500), text(f"{shown(before)} to {shown(after)} {unit}", x1 + 24, y + 34, 23, kit.MUTED),
                 f'<g class="c{i}">{end(change, x1 + w - 24, y + 14, 38, kit.GREEN)}</g>',
                 box(x1 + 24, y + 50, run, 16, kit.MUTED, 6, 'fill-opacity=".45"'), box(x1 + 24, y + 50, run * share, 16, kit.RESTORED, 6, f'class="e{i}"')]
    # What did not improve belongs to the result.
    body.append(kit.lines(("No clear change: household sizes. Slightly worse, within the limits:", "two-person households, employment, building types."), x1 + 24, y1 + 508, 19, kit.MUTED, spacing=1.4))
    height = y0 + high + 30 if wide else y1 + tall + 30
    description = (f"A synthetic population of {people} was built from the base grid and from CleanCensus 2022. All ten conditions that were fixed before the run hold. "
                   + " ".join(f"{name}: {before:,} to {after:,} {unit}." for name, unit, before, after in data["errors"]))
    return document(width, height, title, description, css, body), data
