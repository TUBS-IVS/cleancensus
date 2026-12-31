#!/usr/bin/env python3
"""Verify that every manual raw input is present, intact, and the right shape.

Run this before starting a long pipeline run:

    python tools/verify_raw_data.py

A missing or misnamed Destatis ZIP, except the one with the fine age groups, is only
``log.warning``-ed and skipped by ``merge``, so the run appears to succeed and then dies
hours later in ``extend`` with ``KeyError: Missing required parent total: ...``.
``--dry-run`` does not catch it either. This script does.

Checks, per source:
  destatis  — all 23 ZIPs from the code registry exist, open cleanly, and contain
              the exact CSV member path for all three grid levels. The fine age
              groups are found by file name (69 paths in all)
  vg250     — GeoPackage has layer v_vg250_gem with Regionalschlüssel_ARS @ 25832
  regiostar — workbook has sheet "Gemeindereferenz (inkl. Kreise)" with the four
              RS* columns enrich.py:_normalize_bbsr2022 reads
  genesis    — CSV exists and is Gemeinde-level (12-digit ARS codes), not the
              Bundesland-level default export; its one 'Deutschland' column has
              one valid count per age 0-100 (the ages stage derives the national
              age vector from it when data/raw/national_age_vector.csv is absent)

Exits 0 if everything needed for a full run is in place, 1 otherwise.
Uses only the standard library — no venv required.
"""
from __future__ import annotations

import ast
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RAW = REPO / "data" / "raw"

# The pipeline's own parser for the national age vector (standard library only).
sys.path.insert(0, str(REPO))
from cleancensus.national_age import (  # noqa: E402
    NationalAgeVectorError,
    read_national_age_vector,
)

GREEN, RED, YELLOW, DIM, RESET = "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[0m"
if not sys.stdout.isatty():
    GREEN = RED = YELLOW = DIM = RESET = ""


def ok(msg: str) -> None:
    print(f"  {GREEN}OK{RESET}    {msg}")


def bad(msg: str) -> None:
    print(f"  {RED}FAIL{RESET}  {msg}")


def warn(msg: str) -> None:
    print(f"  {YELLOW}WARN{RESET}  {msg}")


def check_destatis() -> bool:
    """Cross-check the ZIPs on disk against the registry in destatis_csv.py."""
    print("destatis grid ZIPs")
    src = (REPO / "cleancensus" / "destatis_csv.py").read_text(encoding="utf-8")
    registry: dict[str, dict] = {}
    any_folder: dict[str, dict] = {}  # members given by file name, without the folder
    for node in ast.parse(src).body:
        target = getattr(node, "target", None)
        if isinstance(node, ast.AnnAssign) and getattr(target, "id", "") in (
            "DESTATIS_TABLES",
            "DESTATIS_TOTALS_ONLY",
            "DESTATIS_FINE_AGES",
        ):
            tables = ast.literal_eval(node.value)
            registry.update(tables)
            if target.id == "DESTATIS_FINE_AGES":
                any_folder = tables

    if not registry:
        bad("could not parse the ZIP registry out of destatis_csv.py")
        return False

    problems = 0
    checked = 0
    for zname, spec in sorted(registry.items()):
        path = RAW / "destatis" / zname
        if not path.exists():
            bad(f"missing: {zname}")
            problems += 1
            continue
        try:
            zf = zipfile.ZipFile(path)
            if zf.testzip() is not None:
                bad(f"corrupt archive: {zname}")
                problems += 1
                continue
            members = zf.namelist()
        except zipfile.BadZipFile:
            bad(f"not a valid ZIP (truncated download or HTML error page): {zname}")
            problems += 1
            continue
        cell_csv = {"100m": spec["cell_csv"]} if "cell_csv" in spec else {}
        for level, want in (spec["csv_names"] | cell_csv).items():
            checked += 1
            if zname in any_folder:
                found = sum(m.rsplit("/", 1)[-1] == want for m in members)
                if found != 1:
                    bad(f"{zname} [{level}] {found} members named {want}, expected 1")
                    problems += 1
            elif want not in members:
                bad(f"{zname} [{level}] missing member: {want}")
                problems += 1

    if problems == 0:
        ok(f"{len(registry)} ZIPs, {checked} member paths verified")
    return problems == 0


def check_vg250() -> bool:
    print("BKG VG250 GeoPackage")
    path = RAW / "vg250" / "DE_VG250.gpkg"
    if not path.exists():
        bad("missing: data/raw/vg250/DE_VG250.gpkg")
        return False
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        cur = con.cursor()
        layers = {r[0] for r in cur.execute("SELECT table_name FROM gpkg_contents")}
        if "v_vg250_gem" not in layers:
            bad(f"layer v_vg250_gem not found (have {len(layers)} layers)")
            return False
        cols = {r[1] for r in cur.execute('PRAGMA table_info("v_vg250_gem")')}
        if "Regionalschlüssel_ARS" not in cols:
            bad("layer v_vg250_gem has no Regionalschlüssel_ARS column")
            return False
        n = cur.execute('SELECT COUNT(*) FROM "v_vg250_gem"').fetchone()[0]
        srs = cur.execute(
            "SELECT srs_id FROM gpkg_contents WHERE table_name='v_vg250_gem'"
        ).fetchone()[0]
        if srs != 25832:
            bad(f"expected EPSG:25832, found {srs}")
            return False
        ok(f"layer v_vg250_gem, {n:,} Gemeinden, EPSG:{srs}")
        return True
    except sqlite3.Error as exc:
        bad(f"cannot read GeoPackage: {exc}")
        return False
    finally:
        try:
            con.close()
        except Exception:
            pass


def _xlsx_sheet_header(path: Path, sheet_name: str) -> list[str] | None:
    """First row of the named sheet, without needing openpyxl."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    rns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    with zipfile.ZipFile(path) as z:
        rels = dict(
            re.findall(
                r'Id="([^"]+)"[^>]*Target="([^"]+)"',
                z.read("xl/_rels/workbook.xml.rels").decode("utf-8", "replace"),
            )
        )
        target = None
        for sheet in ET.fromstring(z.read("xl/workbook.xml")).iter(ns + "sheet"):
            if sheet.get("name") == sheet_name:
                target = rels.get(sheet.get(rns + "id", ""))
        if target is None:
            return None
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(ns + "si"):
                shared.append("".join(t.text or "" for t in si.iter(ns + "t")))
        part = target if target.startswith("xl/") else "xl/" + target.lstrip("/")
        row = next(iter(ET.fromstring(z.read(part)).iter(ns + "row")), None)
        if row is None:
            return []

        def value(cell) -> str:
            if cell.get("t") == "inlineStr":
                return "".join(t.text or "" for t in cell.iter(ns + "t"))
            v = cell.find(ns + "v")
            if v is None or v.text is None:
                return ""
            return shared[int(v.text)] if cell.get("t") == "s" else v.text

        return [value(c) for c in row.findall(ns + "c")]


def check_regiostar() -> bool:
    print("BBSR RegioStaR workbook")
    path = RAW / "regiostar" / "bbsr-referenz-gebietsstand-2022.xlsx"
    if not path.exists():
        bad("missing: data/raw/regiostar/bbsr-referenz-gebietsstand-2022.xlsx")
        return False
    sheet = "Gemeindereferenz (inkl. Kreise)"
    try:
        header = _xlsx_sheet_header(path, sheet)
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
        bad(f"cannot read workbook: {exc}")
        return False
    if header is None:
        bad(f"sheet {sheet!r} not found")
        return False
    need = ["RS22022", "RSS2022", "RS72022", "RS52022"]
    missing = [c for c in need if c not in header]
    if missing:
        bad(f"sheet {sheet!r} missing columns: {', '.join(missing)}")
        return False
    ok(f"sheet {sheet!r} with {', '.join(need)}")
    return True


def check_genesis() -> bool:
    print("GENESIS 1000A-2027 CSV")
    path = RAW / "genesis" / "1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv"
    if not path.exists():
        bad("missing: data/raw/genesis/"
            "1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv")
        print(f"        {DIM}ergebnisse.zensus2022.de/datenbank/online/table/1000A-2027")
        print(f"        -> Anpassen -> Gemeinden -> CSV{RESET}")
        return False

    size_mb = path.stat().st_size / 1e6
    text = path.read_bytes().decode("utf-8-sig", "ignore")
    lines = text.splitlines()
    good = True

    # (a) _build_geo_schema locates the geo header by looking for a row with >=3
    #     cells whose first token is a 12-digit ARS. A Bundesland-level export
    #     ("01 Schleswig-Holstein") has none.
    twelve = re.compile(r"^\d{12}$")
    if any(
        sum(
            1
            for cell in line.split(";")
            if (parts := cell.split()) and twelve.match(parts[0])
        )
        >= 3
        for line in lines[:40]
    ):
        ok(f"Gemeinde-level export ({size_mb:,.1f} MB, 12-digit ARS columns)")
    else:
        bad("not a Gemeinde-level export — no 12-digit ARS column codes found")
        print(f"        {DIM}The default export is Bundesland-level and fails in")
        print(f"        _build_geo_schema with 'Geo header line not found.'")
        print(f"        Re-export with Anpassen -> regional level = Gemeinden.{RESET}")
        good = False

    # (b) _find_block_bounds needs the two leading label columns to be exactly
    #     Geschlecht and Alter: rows "Insgesamt;Insgesamt", "Männlich;Insgesamt"
    #     and "Weiblich;Insgesamt". An export carrying an extra leading Stichtag
    #     column shifts these and the parser cannot find the blocks.
    markers = {"Insgesamt": False, "Männlich": False, "Weiblich": False}
    shifted = False
    for line in lines:
        f = line.split(";")
        if len(f) < 2:
            continue
        if f[0] in markers and f[1] == "Insgesamt":
            markers[f[0]] = True
        elif len(f) > 2 and f[1] in markers and f[2] == "Insgesamt":
            shifted = True

    # (c) Each region occupies 4 columns: Anzahl, flag, %, flag. _build_geo_schema
    #     only pairs a value with its flag when the flag column's sub-header is
    #     blank or "e". Some exports repeat "Anzahl"/"%" on the flag column. If the
    #     region name (two lines above) is repeated there, too, the parser treats the
    #     flag as a SECOND value; it then overwrites the real number with 0.0 and every
    #     count silently becomes zero. Columns without a region name are skipped.
    for i, line in enumerate(lines[:40]):
        cells = [c.strip().lower() for c in line.split(";")]
        if cells.count("anzahl") >= 3:
            regions = [c.strip() for c in lines[i - 2].split(";")] if i >= 2 else []
            if any(
                cells[g] == "anzahl" and cells[g + 1] == "anzahl" and any(regions[g + 1:g + 2])
                for g in range(2, len(cells) - 1, 4)
            ):
                bad("flag columns are labelled 'Anzahl' in the value sub-header")
                print(f"        {DIM}The parser will read each quality flag as a second value")
                print(f"        and overwrite the real count with 0 — every number ends up")
                print(f"        zero with no error raised. Re-export without the value flags")
                print(f"        ('Werte-Kennzeichen'), or blank offsets 1 and 3 of each")
                print(f"        4-column group on line {i + 1}.{RESET}")
                good = False
            break

    if all(markers.values()):
        ok("block markers Insgesamt / Männlich / Weiblich found in columns 1-2")
    else:
        missing = [k for k, v in markers.items() if not v]
        bad(f"block markers not in the expected columns: {', '.join(missing)}")
        if shifted:
            print(f"        {DIM}They appear one column to the right — the export has an")
            print(f"        extra leading column (usually the Stichtag/date). Remove that")
            print(f"        column, or drop the date from the row layout in Anpassen, so")
            print(f"        Geschlecht and Alter are the only two leading columns.{RESET}")
        else:
            print(f"        {DIM}_find_block_bounds needs rows 'Insgesamt;Insgesamt',")
            print(f"        'Männlich;Insgesamt' and 'Weiblich;Insgesamt'. Check that both")
            print(f"        Geschlecht and Alter are row dimensions in the export.{RESET}")
        good = False

    # (d) Without data/raw/national_age_vector.csv the ages stage takes the national
    #     age vector from the 'Deutschland' column. Check it with the same parser,
    #     so a missing, duplicate or non-numeric national count fails here and not
    #     as a silently rescaled population.
    vector = RAW / "national_age_vector.csv"
    try:
        counts = read_national_age_vector(path)
    except NationalAgeVectorError as exc:
        if vector.exists():
            warn(f"{exc}")
            print(f"        {DIM}Not used: {vector.name} is present.{RESET}")
        else:
            bad(f"{exc}")
            print(f"        {DIM}The ages stage derives the national age vector from this")
            print(f"        column. Re-export the table with the Deutschland column, or")
            print(f"        supply data/raw/national_age_vector.csv.{RESET}")
            good = False
    else:
        used = "not used, national_age_vector.csv present" if vector.exists() else "used by ages"
        ok(f"national column 'Deutschland': ages 0-100, total {sum(counts):,.0f} ({used})")

    return good


def main() -> int:
    print(f"cleancensus raw-data check  {DIM}({RAW}){RESET}\n")
    results = {
        "destatis": check_destatis(),
        "vg250": check_vg250(),
        "regiostar": check_regiostar(),
        "genesis": check_genesis(),
    }
    print()
    failed = [k for k, v in results.items() if not v]
    if not failed:
        print(f"{GREEN}All raw inputs present and valid — ready for a full run.{RESET}")
        return 0
    print(f"{RED}Incomplete:{RESET} {', '.join(failed)}")
    if failed == ["genesis"]:
        if (RAW / "national_age_vector.csv").exists():
            print(
                "\nmerge, totals, ages and gemeinde can run now: ages uses\n"
                "data/raw/national_age_vector.csv. gender and the later stages need\n"
                "the GENESIS CSV. Results cache to data/work/, so fetching the CSV\n"
                "later costs nothing."
            )
        else:
            print(
                "\nOnly merge and totals can run now: without\n"
                "data/raw/national_age_vector.csv the ages stage derives the national\n"
                "age vector from the GENESIS CSV. Supply the CSV (needed by gender\n"
                "anyway) or national_age_vector.csv to run ages and gemeinde as well.\n"
                "Results cache to data/work/, so the finished stages are kept."
            )
    return 1


if __name__ == "__main__":
    sys.exit(main())
