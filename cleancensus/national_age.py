"""National single-year age counts from the GENESIS 1000A-2027 table.

The ages stage needs one national count per age 0..100. Without a manual
``national_age_vector.csv`` it takes them from the national column of the
1000A-2027 export, which the gender stage reads anyway.

This parser is strict on purpose. A wrong national vector rescales every grid
cell, and no later check can see it. So the parser:

* finds the national column by its header label ``Deutschland``, never by
  elimination, and requires exactly one such count column;
* reads the raw cell text of the ``Insgesamt`` block, before any permissive
  number conversion;
* requires exactly one finite, non-negative count per age 0..100. A literal
  ``0`` is a valid count. An empty cell, ``X``, ``-`` or a missing age row is
  an error that names the age, the line and the file.

Standard library only: ``tools/verify_raw_data.py`` imports this module for its
preflight check and must run without the project venv.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

NATIONAL_LABEL = "Deutschland"
TOP_AGE = 100

_ARS = re.compile(r"^\d{12}$")
_AGE = re.compile(r"^\s*(\d+)\s+Jahr")
_COUNT = re.compile(r"^\d+(?:[.,]\d+)?$")
_MAX_LISTED = 10


class NationalAgeVectorError(ValueError):
    """The 1000A-2027 table does not give one valid national count per age."""


def _read_rows(path: Path) -> list[list[str]]:
    """Split the export into stripped cells (same decoding as gender_stage)."""
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("utf-8", errors="ignore")
    if "\n" not in text and "\r" in text:
        text = text.replace("\r", "\n")
    text = text.replace("\r\n", "\n").replace("\x00", "").replace(" ", " ")
    lines = text.splitlines()
    sep = ";"
    head = "\n".join(lines[:10])
    if head.count(sep) < 3:
        counts = {s: head.count(s) for s in (";", "\t", ",")}
        sep = max(counts, key=counts.get)
    return [[c.strip() for c in line.split(sep)] for line in lines]


def _cell(row: list[str], col: int) -> str:
    return row[col] if col < len(row) else ""


def _age_of(label: str) -> int | None:
    """Age 0..100 for an age label, None for a total row; raises on anything else."""
    low = label.lower()
    if low.startswith("unter 1 jahr"):
        return 0
    if low.startswith("100 jahre und älter"):
        return 100
    if low == "insgesamt":
        return None
    m = _AGE.match(label)
    if m and int(m.group(1)) < TOP_AGE:
        return int(m.group(1))
    raise ValueError(label)


def _national_column(rows: list[list[str]], start: int, where: str) -> int:
    """Index of the one ``Deutschland`` count column in the header above ``start``."""
    geo = None
    for r in range(start - 1, max(-1, start - 10), -1):
        if sum(1 for c in rows[r] if c.split() and _ARS.match(c.split()[0])) >= 3:
            geo = r
            break
    if geo is None:
        raise NationalAgeVectorError(f"{where}: geography header line not found")
    sub = next((r for r in range(geo + 1, start)
                if any(c.lower().startswith("anzahl") for c in rows[r])), None)
    if sub is None:
        raise NationalAgeVectorError(
            f"{where}: no 'Anzahl' sub-header between line {geo + 1} and line {start + 1}")
    cols = [c for c, label in enumerate(rows[geo])
            if label == NATIONAL_LABEL and _cell(rows[sub], c).lower().startswith("anzahl")]
    if len(cols) != 1:
        found = "no" if not cols else f"{len(cols)}"
        raise NationalAgeVectorError(
            f"{where}: {found} '{NATIONAL_LABEL}' count column(s) in header line "
            f"{geo + 1}; the national age vector needs exactly one")
    return cols[0]


def read_national_age_vector(path) -> list[float]:
    """Return the national counts for ages 0..100 from a 1000A-2027 export.

    Raises :class:`NationalAgeVectorError` if the national column is missing or
    ambiguous, or if any age has no valid count, or more than one row.
    """
    path = Path(path)
    where = str(path)
    rows = _read_rows(path)

    start = next((i for i, r in enumerate(rows) if r[:2] == ["Insgesamt", "Insgesamt"]), None)
    if start is None:
        raise NationalAgeVectorError(f"{where}: no 'Insgesamt;Insgesamt' row")
    end = next((i for i in range(start + 1, len(rows))
                if rows[i][:2] == ["Männlich", "Insgesamt"]), None)
    if end is None:
        raise NationalAgeVectorError(f"{where}: no 'Männlich;Insgesamt' row")
    col = _national_column(rows, start, where)

    found: dict[int, list[tuple[int, str]]] = {}
    problems: list[str] = []
    for i in range(start + 1, end):
        label = _cell(rows[i], 1)
        if not label or label.lower().startswith("davon"):
            continue
        try:
            age = _age_of(label)
        except ValueError:
            problems.append(f"line {i + 1}: unrecognised age label {label!r}")
            continue
        if age is not None:
            found.setdefault(age, []).append((i + 1, _cell(rows[i], col)))

    counts: list[float] = []
    for age in range(TOP_AGE + 1):
        cells = found.get(age, [])
        if not cells:
            problems.append(f"age {age}: no row in the Insgesamt block")
            counts.append(math.nan)
            continue
        if len(cells) > 1:
            lines = ", ".join(str(n) for n, _ in cells)
            problems.append(f"age {age}: {len(cells)} rows (lines {lines})")
        line, raw = cells[0]
        value = float(raw.replace(",", ".")) if _COUNT.match(raw) else math.nan
        if not math.isfinite(value):
            problems.append(f"age {age} (line {line}): {raw!r} is not a count")
        counts.append(value)

    if problems:
        shown = problems[:_MAX_LISTED]
        more = len(problems) - len(shown)
        detail = "; ".join(shown) + (f"; and {more} more" if more else "")
        raise NationalAgeVectorError(
            f"{where}: invalid national age vector (column '{NATIONAL_LABEL}'): {detail}")
    return counts
