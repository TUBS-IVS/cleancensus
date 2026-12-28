"""Prepare year-end municipal controls for the requested study region."""

import csv
import hashlib
import json
import re
from collections import defaultdict
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib import request
from zipfile import BadZipFile

from openpyxl import load_workbook

from .controls import AGE_MIN, load_controls


_ZGB = {"03101", "03102", "03103", "03151", "03153", "03154", "03157", "03158"}
_TABLES = "https://www.regionalstatistik.de/genesisws/downloader/00/tables/"
_ARCHIVE = ("https://www.destatis.de/DE/Themen/Laender-Regionen/Regionales/"
            "Gemeindeverzeichnis/Administrativ/Archiv/GVAuszugJ/")
_AGES = "12411-02-03-5_00.csv"
_HOUSING = "31231-02-01-5_00.csv"
_OUTPUTS = ("municipalities.csv", "age_sex.csv")
# The two single-municipality states are published only at state level.
_STATE_KEYS = {"02": "02000", "11": "11000"}
_BANDS = ("unter 3 Jahre", *[f"{a} bis unter {b} Jahre" for a, b in zip(AGE_MIN[1:], AGE_MIN[2:])],
          "75 Jahre und mehr")


def _checksums(folder):
    return {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in _OUTPUTS}


def _validate(folder: Path, year: int, region: str, sources: dict) -> None:
    if "outputs_sha256" in sources and _checksums(folder) != sources["outputs_sha256"]:
        raise ValueError(f"Annual extract checksum mismatch in {folder}")
    controls = load_controls(folder, year)
    districts = {ars[:5] for ars in controls.ars.unique()}
    if region == "zgb" and districts != _ZGB:
        raise ValueError(f"Incomplete or unexpected districts for {region} in {year}")
    if region == "de" and {key[:2] for key in districts} != {f"{i:02}" for i in range(1, 17)}:
        raise ValueError(f"Incomplete national coverage in {year}")


def _inputs(raw, year):
    register = f"3112{year}_Auszug_GV.xlsx"
    urls = {_AGES: _TABLES + _AGES, _HOUSING: _TABLES + _HOUSING,
            register: _ARCHIVE + register + "?__blob=publicationFile&v=2"}
    files, inputs = {}, {}
    limit = 32 * 1024 * 1024
    for name, url in urls.items():
        path = raw / name
        if path.is_file():
            data = path.read_bytes()
        else:
            try:
                with request.urlopen(url, timeout=45) as response:
                    data = response.read(limit + 1)
            except OSError as exc:
                raise ValueError(f"Cannot retrieve {year} data from {url}: {exc}") from exc
        if len(data) > limit:
            raise ValueError(f"Unexpected size of {name} for {year}")
        files[name] = data
        inputs[url] = {"sha256": hashlib.sha256(data).hexdigest()}
        if name.endswith(".csv"):
            date = re.search(rb"(?m)^31\.12\.\d{4};", data)
            if not date or date[0] != f"31.12.{year};".encode():
                found = date[0][:-1].decode() if date else "no reporting date"
                raise ValueError(f"{name} unavailable for 31.12.{year} (found {found}). "
                                 f"Supply the official snapshot in {raw}")
            stamp = re.search(rb"(?m)^Stand: (.+)", data)
            if stamp:
                inputs[url]["as_of"] = stamp[1].decode("latin-1").strip()
    return files, inputs


def _register(data, year, region):
    try:
        book = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except BadZipFile as exc:
        raise ValueError(f"Invalid municipality register for {year}") from exc
    cities, uninhabited = {}, []
    try:
        sheet = f"Onlineprodukt_Gemeinden3112{year}"
        if sheet not in book.sheetnames:
            raise ValueError(f"Missing annual register sheet for {year}")
        rows = book[sheet].iter_rows(min_row=3, max_col=12, values_only=True)
        header, columns, dates = next(rows, ()), next(rows, ()), next(rows, ())
        date = f"31.12.{year} (Jahr)"
        if (not dates or dates[2] != f"Gebietsstand am {date}" or dates[9] != date
                or "Zensus 2022" not in str(header[9])
                or columns[9:] != ("insgesamt", "männlich", "weiblich")):
            raise ValueError(f"Expected census 2022 register and territory for {date}")
        for row in rows:
            if row[0] != "60":
                continue
            ars = "".join(map(str, row[2:7]))
            if not re.fullmatch("[0-9]{12}", ars):
                raise ValueError(f"Invalid register key {ars}")
            if region == "zgb" and ars[:5] not in _ZGB:
                continue
            if ars in cities or ars in uninhabited:
                raise ValueError(f"Duplicate register key {ars}")
            if row[1] == "66":
                if row[9:] != (0, 0, 0):
                    raise ValueError(f"Nonzero or missing population for uninhabited area {ars}")
                uninhabited.append(ars)
                continue
            cities[ars] = (row[7], *row[9:])
    finally:
        book.close()
    return cities, uninhabited


def _table(data, name, year, keys):
    rows = csv.reader(StringIO(data.decode("latin-1")), delimiter=";")
    if next(rows, []) != [f"Tabelle: {name.split('_')[0]}"]:
        raise ValueError(f"Unexpected table for {name} in {year}")
    headings = []
    for row in rows:
        if not row:
            continue
        if headings is not None and not row[0] and len(row) >= 7:
            headings.append(row)
        if not row[0].startswith("31.12."):
            continue
        if row[0] != f"31.12.{year}" or len(row) != (7 if name == _AGES else 18):
            raise ValueError(f"Unexpected date or columns in {name} for {year}")
        if headings is not None:
            if name == _AGES:
                valid = headings and headings[-1][4:] == ["Insgesamt", "männlich", "weiblich"]
            else:
                pairs = [(r[3], r[9]) for r in headings if len(r) >= 10]
                valid = (("Wohngebäude", "Wohnungen in Wohn- und Nichtwohngebäuden") in pairs
                         and ("Insgesamt", "Insgesamt") in pairs)
            if not valid:
                raise ValueError(f"Unexpected headings in {name} for {year}")
            headings = None
        key = _STATE_KEYS.get(row[1], row[1])
        if key in keys:
            yield key, row


def _regional_tables(files, year, areas):
    housing, ages = {}, {}
    for key, row in _table(files[_HOUSING], _HOUSING, year, areas):
        if key in housing:
            raise ValueError(f"Duplicate housing data for {key}")
        housing[key] = row[3], row[9]
    for key, row in _table(files[_AGES], _AGES, year, areas):
        band = row[3]
        if (key, band) in ages or band not in (*_BANDS, "Insgesamt"):
            raise ValueError(f"Duplicate or unexpected age group for {key}: {band}")
        # A dash can only represent zero if the row, register and district margins all close.
        if not all(x == "-" or x.isdecimal() for x in row[4:]):
            raise ValueError(f"Missing population data for {key}, {band}")
        total, male, female = (0 if x == "-" else int(x) for x in row[4:])
        if total != male + female:
            raise ValueError(f"Sex totals disagree for {key}, {band}")
        ages[key, band] = total, male, female, row[6] == "-" and row[4] != "-"
    return housing, ages


def _comparison(baseline, cities, sources):
    """Keep the original S01 comparison separate from any historical boundary adjustment."""
    if "baseline" not in sources:
        return {}
    prior = {}
    with baseline.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["groups"] == "0" and row["sex"] == "all" and row["complete"] == "True":
                if row["date"] != "2022-05-15" or row["ars"] in prior:
                    raise ValueError(f"Invalid S01 baseline for {row['ars']}")
                prior[row["ars"]] = int(row["total"])
    if prior.keys() != cities.keys():
        sources["baseline_comparison"] = "unavailable_ars_changed"
        return {}
    sources["baseline_comparison"] = "same_ars_without_boundary_adjustment"
    return prior


def _extract(files, year, region, baseline, out, sources):
    cities, sources["uninhabited_ars"] = _register(files[f"3112{year}_Auszug_GV.xlsx"], year, region)
    keys = {ars: ars[:5] if ars.endswith("000") else ars[:5] + ars[-3:] for ars in cities}
    areas = set(keys.values()) | {ars[:5] for ars in cities}
    if region == "de":
        areas.add("DG")
        sources["state_to_district_keys"] = _STATE_KEYS
    housing, ages = _regional_tables(files, year, areas)
    prior = _comparison(baseline, cities, sources)
    totals = defaultdict(int)
    with ((out / "municipalities.csv").open("w", encoding="utf-8", newline="") as municipalities,
          (out / "age_sex.csv").open("w", encoding="utf-8", newline="") as detail):
        m, a = csv.writer(municipalities), csv.writer(detail)
        sex = [f"male_{year}", f"female_{year}"]
        m.writerow(["ars", "ags", "municipality", "residents_2022_05_15", f"residents_{year}_12_31",
                    "change", *sex, f"residential_buildings_{year}", f"dwellings_{year}"])
        a.writerow(["ars", "ags", "source_key", "age_min_inclusive", "age_max_exclusive",
                    f"residents_{year}", *sex, "female_derived_from_total"])
        for ars, (name, total, male, female) in cities.items():
            key, ags = keys[ars], ars[:5] + ars[-3:]
            if key not in housing or ages.get((key, "Insgesamt"), ())[:3] != (total, male, female):
                raise ValueError(f"Missing data or register mismatch for {ars} in {year}")
            change = total - prior[ars] if ars in prior else None
            m.writerow([ars, ags, name, prior.get(ars), total, change, male, female, *housing[key]])
            for band, lower, upper in zip(_BANDS, AGE_MIN, (*AGE_MIN[1:], None)):
                if (key, band) not in ages:
                    raise ValueError(f"Missing age group for {key}, {band}")
                counts = ages[key, band]
                a.writerow([ars, ags, key, lower, upper, *counts])
                for i in (1, 2):
                    totals[ars[:5], band, i] += counts[i]
                    if region == "de":
                        totals["DG", band, i] += counts[i]
    for (key, band, i), count in totals.items():
        if (key, band) not in ages or ages[key, band][i] != count:
            raise ValueError(f"Municipalities disagree with {key} for {band} in {year}")


def prepare_year(source_dir: Path, year: int, region: str) -> Path:
    """Return a validated directory for load_controls, preferring the local ZGB extract.

    Pass the directory containing sources.json (untagged extracts are ZGB).
    Otherwise read annual/raw/<year> below it or fetch the missing official tables.
    The public CSV URLs roll forward. Supply archived originals for older dates.
    """
    if region not in ("zgb", "de"):
        raise ValueError(f"Unknown region {region!r}, expected zgb or de")
    if type(year) is not int or not 2022 <= year <= 9999:
        raise ValueError(f"Expected a census-based reporting year from 2022, got {year!r}")
    manifest = source_dir / "sources.json"
    if manifest.is_file():
        sources = json.loads(manifest.read_text(encoding="utf-8-sig"))
        if (sources.get("reference_date") == f"{year}-12-31"
                and sources.get("region", "zgb") == region):
            _validate(source_dir, year, region, sources)
            return source_dir
    annual = source_dir / "annual"
    raw = annual / "raw" / str(year)
    files, inputs = _inputs(raw, year)
    baseline = source_dir.parent / "S01" / "universe_audit.csv"
    sources = {
        "source": "Statistische Ämter des Bundes und der Länder, Deutschland. dl-de/by-2-0. "
                  "Selected, joined and reshaped.",
        "reference_date": f"{year}-12-31", "region": region, "inputs": inputs,
    }
    if region == "zgb" and baseline.is_file():
        sources["baseline"] = "../S01/universe_audit.csv, groups=0, sex=all, complete=True"
        sources["baseline_sha256"] = hashlib.sha256(baseline.read_bytes()).hexdigest()
    version = hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()[:16]
    folder = annual / str(year) / region / version
    if folder.is_dir():
        cached = json.loads((folder / "sources.json").read_text(encoding="utf-8"))
        if "outputs_sha256" not in cached or any(cached.get(k) != v for k, v in sources.items()):
            raise ValueError(f"Cached inputs or checksums do not match {folder}")
        _validate(folder, year, region, cached)
        return folder
    folder.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder.parent) as temp:
        out = Path(temp)
        _extract(files, year, region, baseline, out, sources)
        sources["outputs_sha256"] = _checksums(out)
        (out / "sources.json").write_text(json.dumps(sources, indent=2, ensure_ascii=False),
                                          encoding="utf-8")
        _validate(out, year, region, sources)
        raw.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            if not (raw / name).exists():
                (raw / name).write_bytes(data)
        out.rename(folder)
    return folder
