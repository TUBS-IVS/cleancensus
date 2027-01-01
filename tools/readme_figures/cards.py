"""Overview cards of the README: a small animated picture, a title and one sentence per part of the method.

Every card is a file of its own, so that the README can link it to its section of the method document. The pictures are
symbols and show no data.
"""
from __future__ import annotations

from collections.abc import Callable

from tools.readme_figures import svgkit as kit
from tools.readme_figures.svgkit import box, loop, path, point

ICON = 144
QUIET, WALL, DARK = "#5a6896", "#1f2947", "#2a3355"
GROW = "transform-box:fill-box;transform-origin:50% 100%;"


def _delayed(name: str, seconds: float) -> str:
    return f'class="{name}" style="animation-delay:{kit.num(seconds, 2)}s"'


def ages() -> tuple[str, str]:
    """Wide age classes split into single ages."""
    css = kit.loop("a", "0%,12%{opacity:1}30%,80%{opacity:0}94%,100%{opacity:1}", "7s ease-in-out")
    css += kit.loop("b", "0%,14%{transform:scaleY(.55);opacity:0}34%,80%{transform:none;opacity:1}94%,100%{transform:scaleY(.55);"
                         "opacity:0}", "7s ease-in-out", GROW)
    heights = [34, 40, 45, 41, 38, 47, 58, 66, 70, 64, 56, 60, 72, 80, 78, 66, 54, 46, 36, 24, 13]
    body = "".join(f'<rect {_delayed("b", i * 0.03)} x="{20 + i * 5}" y="{120 - h}" width="3.6" height="{h}" rx="1.8"'
                   f' fill="{kit.RESTORED}"/>' for i, h in enumerate(heights))
    classes = [(20, 24, 40), (45, 24, 60), (70, 24, 64), (95, 28, 40)]
    return css, body + "".join(f'<rect class="a motion" x="{x}" y="{120 - h}" width="{w}" height="{h}" rx="4"'
                               f' fill="{QUIET}"/>' for x, w, h in classes)


def sexes() -> tuple[str, str]:
    """A population pyramid that opens."""
    css = kit.loop("m", "0%,6%{transform:scaleX(0)}26%,84%{transform:none}96%,100%{transform:scaleX(0)}", "7s ease-in-out")
    body = ""
    for i, (men, women) in enumerate([(8, 15), (20, 26), (33, 35), (43, 42), (36, 34), (30, 29), (32, 30), (25, 23)]):
        y = 24 + i * 12.4
        for x, w, color, origin in ((69 - men, men, kit.PUBLISHED, 69), (75, women, kit.PINK, 75)):
            body += (f'<rect class="m" style="transform-origin:{origin}px 0;animation-delay:{kit.num((7 - i) * 0.08, 2)}s"'
                     f' x="{x}" y="{kit.num(y)}" width="{w}" height="8.4" rx="3" fill="{color}"/>')
    return css, body


def origin() -> tuple[str, str]:
    """One bar, split in two, the second part split in four."""
    css = kit.loop("s", "0%,10%{opacity:0;transform:translateY(-22px)}26%,86%{opacity:1;transform:none}96%,100%{opacity:0;"
                        "transform:none}", "7s ease-in-out")
    body = f'<rect x="22" y="24" width="100" height="22" rx="6" fill="{QUIET}"/>'
    body += (f'<g {_delayed("s", 0)}><rect x="22" y="61" width="66" height="22" rx="6" fill="{kit.PUBLISHED}"/>'
             f'<rect x="92" y="61" width="30" height="22" rx="6" fill="{kit.RESTORED}"/></g>')
    parts = "".join(f'<rect x="{x}" y="98" width="{w}" height="22" rx="4" fill="{c}"/>' for x, w, c in (
        (50, 23, "#ffab3d"), (76, 20, "#ff8f5a"), (99, 14, "#ff7488"), (116, 6, "#ff5fa8")))
    return css, body + f'<path {_delayed("s", 0.9)} fill="{kit.RESTORED}" fill-opacity=".16" d="M92 83h30v15H50z"/>' + (
        f'<g {_delayed("s", 0.9)}>{parts}</g>')


def buildings() -> tuple[str, str]:
    """Lit dwellings first, then the building around them."""
    css = kit.loop("h", "0%,18%{opacity:.08}40%,86%{opacity:1}97%,100%{opacity:.08}", "7s ease-in-out")
    body = (f'<g class="h"><rect x="36" y="22" width="72" height="100" rx="6" fill="{WALL}" stroke="{kit.RESTORED}"'
            f' stroke-width="4"/><path stroke="{kit.RESTORED}" stroke-width="4" stroke-linecap="round" d="M22 122h100"/></g>')
    return css, body + "".join(f'<rect x="{49 + i % 3 * 18}" y="{35 + i // 3 * 21}" width="11" height="13" rx="2"'
                               f' fill="{kit.PUBLISHED}"/>' for i in range(12))


def owners() -> tuple[str, str]:
    """A key that turns."""
    css = kit.loop("k", "0%,14%,86%,100%{transform:rotate(0)}38%,62%{transform:rotate(-90deg)}", "6s ease-in-out",
                   "transform-origin:72px 72px;")
    return css, (f'<circle cx="72" cy="72" r="52" fill="{WALL}"/><g class="k"><circle cx="72" cy="50" r="19" fill="none"'
                 f' stroke="{kit.GREEN}" stroke-width="10"/><path fill="none" stroke="{kit.GREEN}" stroke-width="10"'
                 ' stroke-linecap="round" stroke-linejoin="round" d="M72 70v42M72 94h15M72 111h12"/></g>')


def vacancy() -> tuple[str, str]:
    """Windows go on and off; two stay dark."""
    css = kit.loop("w", f"0%,100%{{fill:{DARK}}}10%,78%{{fill:{kit.RESTORED}}}90%{{fill:{DARK}}}", "8s steps(1,end)",
                   f"fill:{kit.RESTORED};")
    body = (f'<rect x="28" y="22" width="88" height="100" rx="6" fill="{WALL}"/><path stroke="{QUIET}" stroke-width="5"'
            ' stroke-linecap="round" d="M16 122h112"/>')
    for i in range(12):
        place = f'x="{38 + i % 4 * 18.5}" y="{34 + i // 4 * 28}" width="12" height="16" rx="2"'
        body += (f'<rect {place} fill="{kit.BACKGROUND}" stroke="{QUIET}" stroke-width="2"/>' if i in (2, 9) else
                 f'<rect {_delayed("w", i * 7 % 12 * 0.17)} {place}/>')
    return css, body


def noise() -> tuple[str, str]:
    """Scattered counts settle on their curve."""
    shifts = [-17, 13, -9, 19, -15, 10, -20, 14, -11]
    heights = [104, 92, 78, 62, 48, 44, 52, 68, 88]
    css, dots = "", ""
    for i, (shift, y) in enumerate(zip(shifts, heights)):
        css += kit.loop(f"n{i}", f"0%,16%{{transform:translateY({shift}px)}}42%,84%{{transform:none}}"
                                 f"100%{{transform:translateY({shift}px)}}", "7s ease-in-out")
        dots += f'<circle class="n{i}" cx="{24 + i * 12}" cy="{y}" r="5.6" fill="{kit.VIOLET}"/>'
    line = "L".join(f"{24 + i * 12} {y}" for i, y in enumerate(heights))
    return css, f'<path fill="none" stroke="{QUIET}" stroke-width="4" stroke-linejoin="round" d="M{line}"/>{dots}'


def checks() -> tuple[str, str]:
    """Three lines of a list are ticked off."""
    css = kit.loop("t", "0%,8%{stroke-dashoffset:100}18%,88%{stroke-dashoffset:0;opacity:1}96%,100%{stroke-dashoffset:0;opacity:0}",
                   "7s ease-out", "stroke-dasharray:100 100;")
    body = ""
    for i in range(3):
        y = 38 + i * 34
        body += (f'<rect x="24" y="{y - 13}" width="26" height="26" rx="7" fill="{WALL}"/><path stroke="{QUIET}"'
                 f' stroke-width="7" stroke-linecap="round" d="M64 {y}h{(56, 40, 50)[i]}"/><path {_delayed("t", i * 0.7)}'
                 f' pathLength="100" fill="none" stroke="{kit.GREEN}" stroke-width="6.5" stroke-linecap="round"'
                 f' stroke-linejoin="round" d="M30 {y}l6 7l14 -18"/>')
    return css, body


def small():
    css = loop(
        "reveal",
        "0%,10%{opacity:0;transform:scale(.3)}32%,83%{opacity:1;transform:none}96%,100%{opacity:0;transform:scale(.3)}",
        "6s ease-in-out",
        "transform-origin:72px 72px;",
    )
    b = "".join(
        box(24 + 34 * j, 24 + 34 * i, 28, 28, kit.PUBLISHED if (i + j) % 3 == 0 else kit.LINE, 5)
        for i in range(3)
        for j in range(3)
    )
    return css, b + '<g class="reveal">' + box(58, 58, 28, 28, kit.RESTORED, 5) + point(72, 67, 4, kit.PANEL) + path(
        "M65 79q7 -12 14 0", kit.PANEL, 4
    ) + "</g>"


def shared():
    css, b = "", ""
    for i, offset in enumerate([20, -11, 32]):
        y = 31 + 36 * i
        css += loop(
            f"s{i}",
            f"0%,12%{{transform:translateX({offset}px)}}42%,85%{{transform:none}}100%{{transform:translateX({offset}px)}}",
            "7s ease-in-out",
        )
        b += box(20, y, 104, 13, kit.LINE, 5) + f'<g class="s{i}">' + point(61, y + 6.5, 10, kit.PINK) + "</g>"
    return css, b + path("M61 15V129", kit.PINK, 2, 'stroke-dasharray="3 5"')


def local():
    css = ""
    b = path("M15 72H129", kit.LINE, 2, 'stroke-dasharray="5 6"')
    for j in range(2):
        for i in range(2):
            b += box(19 + 58 * j, 19 + 58 * i, 49, 49, kit.PANEL, 8)
        b += point(43 + j * 58, 44, 12, kit.LINE) + point(43 + j * 58, 101, 12, kit.LINE)
    css += loop("shift", "0%,12%,100%{transform:translateX(0)}38%,80%{transform:translateX(58px)}", "7s ease-in-out")
    css += loop("back", "0%,12%,100%{transform:translateX(0)}38%,80%{transform:translateX(-58px)}", "7s ease-in-out")
    return css, b + point(43, 44, 12, kit.RESTORED, 'class="shift"') + point(
        43, 101, 12, kit.PUBLISHED, 'class="shift"'
    ) + point(101, 44, 12, kit.PUBLISHED, 'class="back"') + point(101, 101, 12, kit.RESTORED, 'class="back"')


def homes():
    """Residents that no household of the cell needs move into a home."""
    css = loop("move", "0%,10%{transform:translate(-58px,0)}38%,84%{transform:none}96%,100%{transform:translate(-58px,0)}", "7s ease-in-out")
    b = box(76, 30, 50, 92, WALL, 6, f'stroke="{kit.TEXT}" stroke-width="3.5"') + path("M14 122H130", QUIET, 4)
    for x in (18, 44):
        b += path(f"M{x} 122v-20l11 -10 11 10v20z", kit.PUBLISHED, 3.5) + point(x + 11, 110, 4.5, kit.PUBLISHED)
    return css, b + "".join(f'<g {_delayed("move", i * .12)}>' + point(91 + i % 2 * 20, 46 + i // 2 * 20, 5.5, kit.RESTORED) + "</g>" for i in range(8))


def fitting():
    """Rows and columns are scaled in turn until the sums agree."""
    css = ""
    for name, axis, start in (("rows", "Y", 6), ("cols", "X", 26)):
        css += loop(name, f"0%,{start}%{{transform:none;opacity:0}}{start + 2}%{{opacity:1}}{start + 16}%{{transform:translate{axis}(60px);opacity:1}}"
                          f"{start + 20}%,100%{{transform:translate{axis}(60px);opacity:0}}", "7s ease-in-out")
    css += loop("sum", f"0%,44%{{fill:{QUIET}}}56%,88%{{fill:{kit.GREEN}}}100%{{fill:{QUIET}}}", "7s linear", f"fill:{kit.GREEN};")
    shades = (.9, .35, .6, .45, .8, .3, .25, .55, .95)
    b = "".join(box(20 + 30 * (n % 3), 20 + 30 * (n // 3), 25, 25, kit.PUBLISHED, 5, f'fill-opacity="{s}"') for n, s in enumerate(shades))
    b += "".join(f'<rect class="sum" x="{x}" y="{y}" width="{w}" height="{h}" rx="3"/>' for x, y, w, h in
                 [(114, 20 + 30 * n, 13, 25) for n in range(3)] + [(20 + 30 * n, 114, 25, 13) for n in range(3)])
    return css, b + (f'<rect class="rows motion" x="16" y="16" width="92" height="33" rx="7" fill="none" stroke="{kit.PINK}" stroke-width="4"/>'
                     f'<rect class="cols motion" x="16" y="16" width="33" height="92" rx="7" fill="none" stroke="{kit.PINK}" stroke-width="4"/>')


def weight():
    """The larger a cell, the more its own numbers count beside the pattern of the square."""
    css = loop("fill", "0%,10%{transform:scaleY(.12)}40%,86%{transform:none}97%,100%{transform:scaleY(.12)}", "7s ease-in-out", GROW)
    b = path("M16 124H128", QUIET, 4)
    for n, (x, side, share) in enumerate(((20, 24, .4), (50, 32, .7), (88, 40, 1))):
        high = side * 2.3
        b += box(x, 120 - high, side, high, kit.LINE, 5)
        b += f'<g {_delayed("fill", n * .3)}>{box(x, 120 - high * share, side, high * share, kit.PUBLISHED, 5)}</g>'
    return css, b


def second():
    """Ages between the groups of two tables. The finer groups move them."""
    css = loop("fine", "0%,14%{opacity:.15}30%,86%{opacity:1}97%,100%{opacity:.15}", "7s ease-in-out")
    b = "".join(box(x, 22, w, 13, kit.PUBLISHED, 3, 'fill-opacity=".75"') for x, w in ((20, 32), (56, 32), (92, 32)))
    b += "".join(f'<rect {_delayed("fine", n * .1)} x="{x}" y="109" width="{w}" height="13" rx="3" fill="{kit.PUBLISHED}"/>'
                 for n, (x, w) in enumerate(((20, 14), (38, 14), (56, 24), (84, 40))))
    for n, (tall, before) in enumerate(((56, .55), (46, .7), (20, 1.9), (16, 2.1), (28, 1.1), (38, 1), (50, .85), (42, 1.1), (30, 1), (18, 1.3))):
        css += loop(f"a{n}", f"0%,{22 + n}%{{transform:scaleY({before})}}{38 + n}%,86%{{transform:none}}98%,100%{{transform:scaleY({before})}}",
                    "7s ease-in-out", "transform-origin:0 100px;")
        b += box(20 + 10.6 * n, 100 - tall, 7.6, tall, kit.RESTORED, 2, f'class="a{n}"')
    return css, b


def balance():
    css, b = "", ""
    for i, v in enumerate([30, 76, 45, 68]):
        y = 25 + 26 * i
        css += loop(
            f"b{i}",
            f"0%,12%,100%{{transform:scaleX({[2, 0.5, 1.53, 0.76][i]})}}46%,85%{{transform:none}}",
            "7s ease-in-out",
            "transform-origin:21px 0;",
        )
        b += box(21, y, 102, 17, kit.RESTORED, 4) + box(21, y, v, 17, kit.PUBLISHED, 4, f'class="b{i}"')
    return css, b


CARDS: dict[str, tuple[Callable[[], tuple[str, str]], str, str]] = {
    "noise": (noise, "Census noise", "Ages and households corrected by regression"),
    "missing": (small, "Small cells", "Residents help estimate missing counts"),
    "buildings": (buildings, "Buildings by type", "Hidden buildings estimated from their dwellings"),
    "owners": (owners, "Owners and renters", "Households divided with the owner-occupancy rate"),
    "vacancy": (vacancy, "Vacant dwellings", "Vacancy rates compared with the households"),
    "homes": (homes, "Residents of homes", "People in homes and dormitories of each cell"),
    "fit": (fitting, "Iterative fitting", "Rows and columns scaled until all sums agree"),
    "weight": (weight, "Weight by size", "In most tables, larger cells count more"),
    "ages": (ages, "Single ages", "Two age tables give the ages 0 to 100"),
    "sexes": (sexes, "Men and women", "Male share of each age in the municipality"),
    "origin": (origin, "Country of birth", "Germany and abroad first, then the groups abroad"),
    "linked": (shared, "Shared groups", "The same singles in three tables"),
    "second": (second, "Second count", "Ages corrected with a second age table"),
    "local": (local, "Household mix", "Fixed population and household totals"),
    "totals": (balance, "Category balance", "Balance categories within each cell"),
    "checks": (checks, "Checks", "Sums, shares and gaps of the finished tables"),
}
# width, height, margin, icon, title size, text size, lines of the sentence; a card is shown at half its size
LAYOUTS = {kit.WIDE: (400, 334, 28, 144, 34, 26, 2), kit.PHONE: (316, 318, 22, 116, 30, 24.5, 3)}


def card(name: str, width: int = kit.WIDE) -> str:
    draw, title, sentence = CARDS[name]
    wide, high, margin, icon, title_size, size, most = LAYOUTS[width]
    css, picture = draw()
    words = kit.wrap(sentence, size, wide - 2 * margin)
    if len(words) > most or kit.text_width(title, title_size, 500) > wide - 2 * margin:
        raise ValueError(f"The text of card {name!r} does not fit: {title!r}, {words}")
    line = margin + icon + title_size + 22
    body = (f'<rect width="{wide}" height="{high}" fill="{kit.PANEL}"/><g transform="translate({margin} {margin})'
            f' scale({kit.num(icon / ICON, 3)})"><rect width="{ICON}" height="{ICON}" rx="30" fill="{kit.BACKGROUND}"/>{picture}</g>')
    body += kit.text(title, margin, line, title_size, kit.TEXT, 500)
    body += kit.lines(words, margin, line + size * 1.3 + 6, size, kit.MUTED)
    return kit.document(wide, high, title, sentence, css, [body], radius=26, shown=0.5)
