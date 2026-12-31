"""Map baseline grid cells to the municipal geography of a statistical year-end."""

from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import re
from zipfile import BadZipFile

from openpyxl import load_workbook
import pandas as pd


_CENSUS = date(2022, 5, 15)
_ARS = "RegionalSchlüssel_ARS"
_WIDTHS = {"Gemeinde": 12, "Gemeindeverband": 9, "Kreis": 5, "Region": 4}
_COMPONENTS = {"Land": (0, 2), "Regierungsbezirk": (2, 3), "Kreis": (3, 5),
               "VerwaltungsgemeinschaftTeil1": (5, 7), "VerwaltungsgemeinschaftTeil2": (7, 9),
               "Gemeinde": (9, 12)}
_COLUMNS = ["source", "level", "old", "new", "kind", "name", "legal", "effective"]
_ISSUES = ["cell_id", "ars", "effective", "reason"]


@dataclass
class TerritoryResult:
    cells: pd.DataFrame
    events: pd.DataFrame
    unresolved: pd.DataFrame
    partial_cells: frozenset[str] = frozenset()

    def require_resolved(self) -> pd.DataFrame:
        """Return the input for calibration only if every transition was resolved."""
        if not self.unresolved.empty:
            raise ValueError(f"{len(self.unresolved)} unresolved territorial issues: "
                             f"{self.unresolved.reason.iloc[0]}")
        return self.cells


def _date(value):
    if isinstance(value, datetime):
        return value.date()
    return datetime.strptime(str(value), "%d.%m.%Y").date()


def _annual(path, year):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheets = [s for s in book if s.title.startswith("Gebietsaenderungen")]
        if len(sheets) != 1:
            raise ValueError(f"Missing change table for {year}")
        rows = sheets[0].iter_rows(max_col=13, values_only=True)
        title, header, dates = (next(rows, ()) for _ in range(3))
        if (not title or title[0] != f"Gebietsänderungen vom 01.01. - 31.12.{year}"
                or not header or header[0] != "Kennziffer" or dates[11:] != ("juristisch", "statistisch")):
            raise ValueError(f"Expected complete Destatis change table for {year}")
        found = False
        for number, row in enumerate(rows, 4):
            if not any(row) or (not row[1] and not any(row[2:])):
                continue
            code, level, old, ags, _, kind, _, _, new, target_ags, name, legal, effective = row
            source = f"{path.name}:{number} {code}"
            old = str(old)
            new = None if new is None else str(new)
            kind = str(kind).replace(" ", "")
            if level not in _WIDTHS or kind not in {"1", "2", "3", "4", "3,4"}:
                raise ValueError(f"Unknown administrative change at {source}")
            width = _WIDTHS[level]
            for key, short in ((old, ags), (new, target_ags)):
                if key is None and width < 12 and kind == "1" and old is not None:
                    continue  # Dissolved associations sometimes have no successor.
                if not re.fullmatch(f"[0-9]{{{width}}}", str(key)) or (
                        width == 12 and str(short) != key[:5] + key[-3:]):
                    raise ValueError(f"Invalid ARS/AGS at {source}")
            if kind == "4" and old != new:
                raise ValueError(f"Rename changes key at {source}")
            found = True
            yield source, level, old, new, kind, name, _date(legal), _date(effective)
        if not found:
            raise ValueError(f"No change records in {year} workbook")
    finally:
        book.close()


def load_changes(folder: Path, year: int) -> pd.DataFrame:
    """Read each full Destatis YYYY.xlsx, retaining both dates for the audit.

    Population controls use the statistical effective date, which can differ
    from the legal date and the year embedded in the case number.
    """
    if type(year) is not int or not 2022 <= year <= 9999:
        raise ValueError("Expected a reporting year from 2022")
    manifest = folder / "sources.json"
    if manifest.is_file():
        sources = json.loads(manifest.read_text(encoding="utf-8-sig"))
        for name, digest in sources["sha256"].items():
            if re.fullmatch(r"[0-9]{4}\.xlsx", name) and int(name[:4]) > year:
                continue
            path = folder / name
            if path.parent != folder or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f"Territorial source checksum mismatch: {name}")
    records = []
    for y in range(2022, year + 1):
        records.extend(_annual(folder / f"{y}.xlsx", y))
    events = pd.DataFrame(records, columns=_COLUMNS)
    # Local gazettes can record smaller transfers absent from the federal lists.
    supplement = folder / "supplement.csv"
    if supplement.is_file():
        extra = pd.read_csv(supplement, dtype=str, keep_default_na=False)
        if "cell_id" not in extra:
            extra["cell_id"] = ""
        snapshot = extra.kind.eq("snapshot")
        if not (extra.level.eq("Gemeinde") & (extra.kind.isin(["1", "2", "3", "4"]) | snapshot)
                & extra.old.str.fullmatch("[0-9]{12}")
                & (extra.new.str.fullmatch("[0-9]{12}") | (snapshot & extra.new.eq("")))
                & (snapshot == extra.cell_id.str.strip().ne(""))
                & extra.source.str.strip().ne("") & (~extra.kind.eq("4") | extra.old.eq(extra.new))).all():
            raise ValueError("Invalid local territorial supplement")
        extra["legal"] = extra.legal.mask(snapshot).map(date.fromisoformat, na_action="ignore")
        extra["effective"] = extra.effective.map(date.fromisoformat)
        events = pd.concat([events, extra], ignore_index=True)
    active = (events.effective > _CENSUS) & (events.effective <= date(year, 12, 31))
    return events[active].sort_values("effective", kind="stable", ignore_index=True)


def _proof(evidence):
    if evidence is None:
        return {}
    if not {"cell_id", "ars", "effective", "source"}.issubset(evidence):
        raise ValueError("Spatial evidence needs cell_id, ars, effective and source")
    proof = {}
    for row in evidence.itertuples(index=False):
        if not isinstance(row.source, str) or not row.source.strip():
            raise ValueError("Missing spatial evidence source")
        key = date.fromisoformat(str(row.effective)), row.cell_id
        proof.setdefault(key, set()).add(row.ars)
    return proof


def _advance(frame, events, ids, keys, proof):
    issues = []
    blocked = set()
    partial_cells = set()
    for day, group in events.groupby("effective"):
        # Simultaneous changes refer to the same pre-change geography. Municipal
        # records take precedence over their parent association or district.
        spatial = group.kind.eq("snapshot")
        changes = {key: rows for key, rows in group[~spatial].groupby("old")}
        before = keys.copy()
        for old in before.unique():
            prefix = next((old[:n] for n in (12, 9, 5) if old[:n] in changes), None)
            if prefix is None:
                continue
            rows = changes[prefix]
            if len(prefix) < 12 and set(rows.kind) == {"4"}:
                continue
            targets = {r.new + old[len(prefix):]: r.name for r in rows.itertuples() if r.new}
            partial = "2" in set(rows.kind)
            if partial:
                targets.setdefault(old, None)
            mask = before.eq(old) & ~ids.isin(blocked)
            if len(targets) == 1 and not partial and not (len(prefix) < 12 and "1" in set(rows.kind)):
                destination = next(iter(targets))
                keys.loc[mask] = destination
                if "municipality" in frame and len(prefix) == 12:
                    frame.loc[mask, "municipality"] = targets[destination]
                continue
            # Follow cells through earlier renumberings. Even when all sampled
            # cells move together, a split does not transfer a whole census.
            partial_cells.update(ids[mask])
            for index in ids.index[mask]:
                cell = ids.at[index]
                choices = proof.get((day, cell), set())
                if len(choices) != 1 or not choices.issubset(targets):
                    issues.append((cell, old, day, f"Missing or ambiguous assignment for {old} on {day}"))
                    blocked.add(cell)
                    continue
                destination = next(iter(choices))
                keys.at[index] = destination
                if "municipality" in frame and len(prefix) == 12 and targets[destination]:
                    frame.at[index, "municipality"] = targets[destination]
        # A dated map describes the resulting grid assignment, without
        # implying a legal transfer of the entire municipality on that date.
        if spatial.any():
            for cell, rows in group[spatial].groupby("cell_id"):
                partial_cells.add(cell)
                if cell in blocked:
                    continue
                for index in ids.index[ids.eq(cell)]:
                    old = keys.at[index]
                    if not rows.old.eq(old).all() or rows.new.nunique() != 1 or not rows.new.iloc[0]:
                        issues.append((cell, old, day, f"Unverified boundary at {cell} on {day}"))
                        blocked.add(cell)
                        continue
                    keys.at[index] = rows.new.iloc[0]
                    if "municipality" in frame:
                        frame.at[index, "municipality"] = rows.name.iloc[0]
    return pd.DataFrame(issues, columns=_ISSUES), frozenset(partial_cells)


def reconcile_territory(cells: pd.DataFrame, folder: Path, year: int, *,
                        evidence: pd.DataFrame | None = None) -> TerritoryResult:
    """Replay changes before selecting the target municipalities or calibrating.

    Supply a verified cell-to-ARS lookup (cell_id, effective ISO date, ars,
    source) for partial transfers and splits, including retained cells. Grid
    parents never identify a municipality. Unresolved cells keep their last
    known key for audit only. Files supplement.csv and evidence.csv in the
    change folder add local gazette events and verified spatial assignments.
    Use require_resolved() before calibration. Check uninhabited areas against
    the annual register separately, even if no administrative change occurred.
    """
    frame = cells.copy()
    frame.index = pd.RangeIndex(len(frame))
    ids = frame["cell_id" if "cell_id" in frame else "GITTER_ID_100m"]
    keys = frame["ars" if "ars" in frame else _ARS].astype(object)
    if ids.isna().any() or ids.duplicated().any():
        raise ValueError("Expected unique cell_id values")
    if "GITTER_ID_100m" in frame and not ids.astype(object).equals(frame.GITTER_ID_100m.astype(object)):
        raise ValueError("Conflicting cell_id columns")
    if not keys.map(lambda key: isinstance(key, str) and bool(re.fullmatch("[0-9]{12}", key))).all():
        raise ValueError("Invalid 12-digit ars")
    if _ARS in frame and not frame[_ARS].astype(object).equals(keys):
        raise ValueError("Conflicting ars columns")
    if "ags" in frame and not (keys.str[:5] + keys.str[-3:]).equals(frame.ags.astype(object)):
        raise ValueError("Invalid ags for ars")
    try:
        events = load_changes(folder, year)
    except (OSError, BadZipFile) as exc:
        issues = pd.DataFrame([(None, None, None, str(exc))], columns=_ISSUES)
        return TerritoryResult(cells.copy(), pd.DataFrame(columns=_COLUMNS), issues)
    if (folder / "evidence.csv").is_file():
        local = pd.read_csv(folder / "evidence.csv", dtype=str)
        evidence = local if evidence is None else pd.concat([local, evidence], ignore_index=True)
    issues, partial_cells = _advance(frame, events, ids, keys, _proof(evidence))
    for column in ("ars", _ARS):
        if column in frame:
            frame[column] = keys
    frame["ags"] = keys.str[:5] + keys.str[-3:]
    for column, (start, stop) in _COMPONENTS.items():
        if column in frame:
            frame[column] = keys.str[start:stop]
    frame.index = cells.index
    return TerritoryResult(frame, events, issues, partial_cells)
