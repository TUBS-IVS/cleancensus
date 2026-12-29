"""Small SVG toolkit for figures that GitHub shows through ``<img>``.

GitHub shows the SVG files of a repository with inline styles only: no script, no external or embedded font, no raster
image. Every text is therefore drawn as glyph outlines (Barlow, SIL Open Font License), and motion is CSS ``@keyframes``
only. Every figure is complete without motion: ``prefers-reduced-motion`` switches all animations off.

Each figure exists twice, WIDE for a column of 550 to 900 px and PHONE for a column of about 350 px. Both use the same
type sizes in their own coordinates, so that text stays readable on either screen.
"""
from __future__ import annotations

import functools
import re
from collections.abc import Iterable
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

FONTS = Path(__file__).parent / "fonts"

BACKGROUND, PANEL, LINE = "#070b16", "#0e1630", "#27335a"
TEXT, MUTED = "#eef1f8", "#98a3bd"
PUBLISHED, RESTORED = "#3fb2ff", "#ffab3d"  # numbers in the census tables, numbers added by the harmonization
GREEN, PINK, VIOLET = "#7dea7a", "#ff5fa8", "#8b7dff"
WIDE, PHONE = 1280, 720  # width of the drawing area
SMALL, LABEL = 24, 28  # type sizes: axes and notes, values


def num(value: float, digits: int = 1) -> str:
    """Shortest decimal text: 0.50 -> .5, 12.0 -> 12."""
    out = f"{value:.{digits}f}"
    if "." in out:
        out = out.rstrip("0").rstrip(".")
    if out in ("-0", ""):
        return "0"
    return out.replace("0.", ".", 1) if out.startswith(("0.", "-0.")) else out


@functools.lru_cache(maxsize=None)
def _face(weight: int):
    font = TTFont(FONTS / f"Barlow-{weight}.ttf")
    return font.getGlyphSet(), font.getBestCmap(), font["head"].unitsPerEm


def text_width(content: str, size: float, weight: int = 400) -> float:
    glyphs, cmap, em = _face(weight)
    return sum(glyphs[cmap[ord(c)]].width for c in content) * size / em


def text(content: str, x: float, y: float, size: float, fill: str = TEXT, weight: int = 400, anchor: str = "start") -> str:
    """One line of text. The outlines are referenced only; ``document`` adds each one it finds once."""
    glyphs, cmap, em = _face(weight)
    at = -{"start": 0.0, "middle": 0.5, "end": 1.0}[anchor] * text_width(content, size, weight)
    out = []
    for char in content:
        if char != " ":
            out.append(f'<use href="#g{weight}_{num(size)}_{ord(char)}" x="{num(at)}"/>')
        at += glyphs[cmap[ord(char)]].width * size / em
    return f'<g fill="{fill}" transform="translate({num(x)} {num(y)})">{"".join(out)}</g>'


def _outlines(content: str) -> str:
    """Definitions of all glyphs that ``text`` refers to."""
    out = []
    for key in sorted(set(re.findall(r'href="#g(\d+_[\d.]+_\d+)"', content))):
        weight, size, code = (float(part) for part in key.split("_"))
        glyphs, cmap, em = _face(int(weight))
        pen = SVGPathPen(glyphs, ntos=num)
        glyphs[cmap[int(code)]].draw(TransformPen(pen, (size / em, 0, 0, -size / em, 0, 0)))
        out.append(f'<path id="g{key}" d="{pen.getCommands()}"/>')
    return "".join(out)


def lines(content: Iterable[str], x: float, y: float, size: float, fill: str = TEXT, weight: int = 400,
          anchor: str = "start", spacing: float = 1.3) -> str:
    return "".join(text(line, x, y + i * size * spacing, size, fill, weight, anchor) for i, line in enumerate(content))


def wrap(content: str, size: float, width: float, weight: int = 400) -> list[str]:
    out = [""]
    for word in content.split():
        longer = f"{out[-1]} {word}".strip()
        if out[-1] and text_width(longer, size, weight) > width:
            out.append(word)
        else:
            out[-1] = longer
    return out


def digits(prefix: str, size: float, weight: int = 500) -> str:
    """Definitions ``<prefix>0`` ... ``<prefix>9`` and ``<prefix>c`` (comma), centered at the origin, for <use>."""
    glyphs, cmap, em = _face(weight)
    out = []
    for char, key in [(str(i), str(i)) for i in range(10)] + [(",", "c")]:
        glyph, pen = glyphs[cmap[ord(char)]], SVGPathPen(glyphs, ntos=num)
        glyph.draw(TransformPen(pen, (size / em, 0, 0, -size / em, -glyph.width * size / em / 2, 0)))
        out.append(f'<path id="{prefix}{key}" d="{pen.getCommands()}"/>')
    return "".join(out)


def loop(name: str, steps: str, timing: str, extra: str = "") -> str:
    """CSS of an endless animation and the class of the same name that uses it."""
    return f"@keyframes {name}{{{steps}}}.{name}{{{extra}animation:{name} {timing} infinite both}}"


def document(width: int, height: float, title: str, description: str, style: str, body: Iterable[str], defs: str = "",
             radius: float | None = None, shown: float = 1.0) -> str:
    """A rounded dark panel. ``shown`` is the size on the page relative to the drawing units."""
    radius = radius if radius is not None else (20 if width == WIDE else 26)
    size, content = f'width="{num(width)}" height="{num(height)}"', "".join(body)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{num(width * shown)}" height="{num(height * shown)}"'
        f' viewBox="0 0 {num(width)} {num(height)}" role="img" aria-labelledby="t d"><title id="t">{title}</title>'
        f'<desc id="d">{description}</desc><style>{style}@media (prefers-reduced-motion:reduce)'
        "{*{animation:none!important}.motion{display:none}}</style>"
        f'<defs><clipPath id="card"><rect {size} rx="{radius}"/></clipPath>{defs}{_outlines(content)}</defs>'
        f'<g clip-path="url(#card)"><rect {size} fill="{BACKGROUND}"/>{content}</g></svg>\n')


def box(x, y, w, h, fill=LINE, r=6, attr=""):
    return f'<rect x="{num(x)}" y="{num(y)}" width="{num(w)}" height="{num(h)}" rx="{r}" fill="{fill}" {attr}/>'


def point(x, y, r, color, attr=""):
    return f'<circle cx="{num(x)}" cy="{num(y)}" r="{r}" fill="{color}" {attr}/>'


def path(d, c, w=3, attr=""):
    return (
        f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" {attr}/>'
    )


def mid(s, x, y, size=25, color=TEXT, weight=500):
    return text(s, x, y, size, color, weight, "middle")


def end(s, x, y, size=25, color=TEXT, weight=500):
    return text(s, x, y, size, color, weight, "end")


def lock(x, y, color):
    return (
        '<g transform="translate('
        + str(x)
        + " "
        + str(y)
        + ')">'
        + path("M-6 -5v-4a6 6 0 0 1 12 0v4", color, 2.4)
        + box(-9, -5, 18, 14, color, 3)
        + point(0, 1.5, 2, BACKGROUND)
        + "</g>"
    )
