"""National age vector for the ages stage: a supplied CSV is kept, otherwise it is derived.

``ages_stage._load_nat`` first looks for ``national_age_vector.csv`` (the notebook-era input,
table 1000A-1008 copied by hand). If none exists it falls back to the "Deutschland" column of
the GENESIS 1000A-2027 table that the gender stage already needs. The fallback must give the
same vector, bit for bit, as a correctly written CSV of the same numbers, so that switching
between the two never changes a result.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from cleancensus import ages_stage
from cleancensus.ages_stage import load_national_single_years
from cleancensus.gender_stage import load_age_csv_to_matrices

AGES = range(101)
LABELS = ["Unter 1 Jahr", "1 Jahr"] + [f"{a} Jahre" for a in range(2, 100)] + ["100 Jahre und älter"]


def _write_1000a(path: Path, columns: dict[str, list[int]]) -> None:
    """Write a small table in the layout of the GENESIS 1000A-2027 CSV export.

    ``columns`` maps a geo label ("Deutschland" or "<12-digit ARS> <name>") to 101 counts
    (ages 0..100). Each geo has 4 cells: count, flag, share, flag.
    """
    geos = list(columns)
    lines = [
        "Tabelle: 1000A-2027",
        ";" * (1 + 4 * len(geos)),
        ";;" + ";".join(";".join([g] * 4) for g in geos),
        ";;" + ";".join(";".join(["Personen"] * 4) for _ in geos),
        ";;" + ";".join("Anzahl;;%;" for _ in geos),
    ]
    blocks = {
        "Insgesamt": {g: v for g, v in columns.items()},
        "Männlich": {g: [x // 2 for x in v] for g, v in columns.items()},
        "Weiblich": {g: [x - x // 2 for x in v] for g, v in columns.items()},
    }
    for block, cols in blocks.items():
        lines.append(f"{block};Insgesamt;" + ";".join(f"{sum(cols[g])};e;100,0;e" for g in geos))
        for i, label in enumerate(LABELS):
            lines.append(f"{block};{label};" + ";".join(f"{cols[g][i]};e;-;" for g in geos))
    lines += [
        "__________",
        "© Statistische Ämter des Bundes und der Länder, Deutschland, 2026.",
        "Stand: 20.08.2026 / 11:35:27",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _national_counts() -> list[int]:
    rng = np.random.default_rng(7)
    counts = rng.integers(50_000, 1_300_000, size=101)
    counts[0], counts[100] = 744_151, 16_761  # both ends must survive
    return [int(x) for x in counts]


@pytest.fixture()
def setup(tmp_path):
    """Data root with a 1000A-2027 table and no national_age_vector.csv."""
    nat = _national_counts()
    gemeinde = [max(0, x // 1000) for x in nat]
    csv_1000a = tmp_path / "data" / "raw" / "genesis" / "1000A-2027.csv"
    csv_1000a.parent.mkdir(parents=True)
    _write_1000a(csv_1000a, {
        "Deutschland": nat,
        "010010000000 Flensburg, Stadt": gemeinde,
        "010020000000 Kiel, Landeshauptstadt": gemeinde,
    })
    (tmp_path / "data" / "work").mkdir()
    cfg = SimpleNamespace(work_dir=tmp_path / "data" / "work", gemeinde_age_csv_path=csv_1000a)
    return cfg, nat, tmp_path / "data" / "raw" / "national_age_vector.csv"


def _write_vector_csv(path: Path, counts: list[int]) -> None:
    """national_age_vector.csv in the format load_national_single_years expects."""
    pd.DataFrame({"Alter": [f"{a} Jahre" for a in AGES], "Zahl": counts}).to_csv(
        path, sep=";", index=False)


def test_fallback_equals_a_correct_csv_bit_for_bit(setup, tmp_path):
    cfg, nat, _ = setup
    derived = ages_stage._load_nat(cfg)

    csv = tmp_path / "same_numbers.csv"
    _write_vector_csv(csv, nat)
    from_csv = load_national_single_years(csv)

    assert derived.dtype == from_csv.dtype == np.float64
    assert derived.index.equals(pd.RangeIndex(0, 101))
    assert from_csv.index.equals(derived.index)
    assert np.array_equal(derived.to_numpy().view(np.int64), from_csv.to_numpy().view(np.int64))
    assert derived[0] == 744_151 and derived[100] == 16_761
    assert derived.sum() == sum(nat)


def test_supplied_csv_is_kept(setup):
    cfg, nat, vector_csv = setup
    supplied = [2 * x + 1 for x in nat]  # deliberately different from the 1000A-2027 column
    _write_vector_csv(vector_csv, supplied)

    got = ages_stage._load_nat(cfg)

    assert got.tolist() == [float(x) for x in supplied]


def test_only_the_data_root_is_searched(setup, tmp_path, monkeypatch):
    """A file elsewhere, such as on a network drive, must not decide where the counts come from."""
    cfg, _, _ = setup
    looked_at = []
    for owner in (os.path, Path):
        exists = owner.exists
        monkeypatch.setattr(owner, "exists", lambda p, exists=exists: looked_at.append(Path(p)) or exists(p))

    ages_stage._load_nat(cfg)

    assert looked_at
    assert [p for p in looked_at if not p.is_relative_to(tmp_path / "data")] == []


def test_fallback_is_announced(setup):
    # A handler on the module logger itself, not caplog: once logsetup has run (test_cli and others),
    # the "cleancensus" logger stops propagating and caplog's root handler sees nothing.
    cfg, _, _ = setup
    seen = []

    class _Collect(logging.Handler):
        def emit(self, record):
            seen.append(record.getMessage())

    handler = _Collect(logging.WARNING)
    ages_stage.log.addHandler(handler)
    try:
        ages_stage._load_nat(cfg)
    finally:
        ages_stage.log.removeHandler(handler)
    assert any("falling back" in m for m in seen)


# ---------------------------------------------------------------------------
# R1-01 / R1-02: the fallback and the preflight must take the national counts from
# exactly one column labelled "Deutschland", and must refuse any age without one
# valid count. A wrong national vector rescales every grid cell without any error.
# ---------------------------------------------------------------------------

import importlib.util  # noqa: E402

from cleancensus.national_age import NationalAgeVectorError, read_national_age_vector  # noqa: E402

GENESIS_NAME = "1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv"
FLENSBURG = "010010000000 Flensburg, Stadt"
KIEL = "010020000000 Kiel, Landeshauptstadt"
STATE = "03 Niedersachsen"   # a Bundesland label: not a 12-digit ARS, not "Deutschland"


def _verify_raw_data():
    path = Path(__file__).resolve().parent.parent / "tools" / "verify_raw_data.py"
    spec = importlib.util.spec_from_file_location("verify_raw_data_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _genesis_root(tmp_path: Path, columns: dict[str, list[int]]):
    """A data root with the 1000A-2027 table where the pipeline and the preflight look."""
    raw = tmp_path / "data" / "raw"
    csv_1000a = raw / "genesis" / GENESIS_NAME
    csv_1000a.parent.mkdir(parents=True)
    _write_1000a(csv_1000a, columns)
    (tmp_path / "data" / "work").mkdir()
    cfg = SimpleNamespace(work_dir=tmp_path / "data" / "work", gemeinde_age_csv_path=csv_1000a)
    return cfg, raw, csv_1000a


def _edit_total_row(csv_1000a: Path, label: str, edit) -> None:
    """Apply ``edit(cells)`` to the cells of one row of the Insgesamt block."""
    lines = csv_1000a.read_text(encoding="utf-8").splitlines()
    prefix = f"Insgesamt;{label};"
    idx = next(i for i, ln in enumerate(lines) if ln.startswith(prefix))
    new = edit(lines[idx].split(";"))
    if new is None:
        del lines[idx]
    else:
        lines[idx] = ";".join(new)
    csv_1000a.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _preflight(monkeypatch, raw: Path, capsys):
    mod = _verify_raw_data()
    monkeypatch.setattr(mod, "RAW", raw)
    good = mod.check_genesis()
    return good, capsys.readouterr().out


def _gemeinde() -> list[int]:
    return [max(0, x // 1000) for x in _national_counts()]


HEADER_ORDERS = {
    "national_first": lambda nat, gem: {"Deutschland": nat, FLENSBURG: gem, KIEL: gem},
    "national_after_state": lambda nat, gem: {
        "Deutschland": nat, STATE: [1000] * 101, FLENSBURG: gem, KIEL: gem},
    "state_first_national_last": lambda nat, gem: {
        STATE: [1000] * 101, FLENSBURG: gem, KIEL: gem, "Deutschland": nat},
    "national_between_gemeinden": lambda nat, gem: {FLENSBURG: gem, "Deutschland": nat, KIEL: gem},
}


@pytest.mark.parametrize("order", list(HEADER_ORDERS))
def test_national_column_is_found_by_header_in_any_order(tmp_path, monkeypatch, capsys, order):
    nat = _national_counts()
    cfg, raw, _ = _genesis_root(tmp_path, HEADER_ORDERS[order](nat, _gemeinde()))

    got = ages_stage._load_nat(cfg)

    assert got.tolist() == [float(x) for x in nat]
    assert got.sum() == sum(nat)            # not 101,000 from the state column
    good, out = _preflight(monkeypatch, raw, capsys)
    assert good, out
    assert f"total {sum(nat):,}" in out


@pytest.mark.parametrize("area_above_flags,accepted", [(False, True), (True, False)])
def test_flag_columns_called_anzahl_matter_only_below_an_area(
        tmp_path, monkeypatch, capsys, area_above_flags, accepted):
    """The gender parser skips columns without an area; below one, the flag counts as a value."""
    gem = _gemeinde()
    areas = ["Deutschland", FLENSBURG, KIEL, "010030000000 Lübeck, Hansestadt"]
    _, raw, path = _genesis_root(tmp_path, {a: gem for a in areas} | {"Deutschland": _national_counts()})
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[4] = ";;" + ";".join(["Anzahl;Anzahl;%;%"] * 4)
    if not area_above_flags:
        lines[2] = ";;" + ";".join(f"{a};;;" for a in areas)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    total, _, _ = load_age_csv_to_matrices(path)
    assert (total[FLENSBURG.split()[0]].iloc[:101].sum() == sum(gem)) == accepted
    good, out = _preflight(monkeypatch, raw, capsys)
    assert good == accepted, out


def test_missing_national_column_is_refused(tmp_path, monkeypatch, capsys):
    gem = _gemeinde()
    cfg, raw, _ = _genesis_root(tmp_path, {STATE: [1000] * 101, FLENSBURG: gem, KIEL: gem})

    with pytest.raises(NationalAgeVectorError, match=r"no 'Deutschland' count column"):
        ages_stage._load_nat(cfg)
    good, out = _preflight(monkeypatch, raw, capsys)
    assert not good
    assert "no 'Deutschland' count column" in out


def test_duplicate_national_column_is_refused(tmp_path, monkeypatch, capsys):
    nat, gem = _national_counts(), _gemeinde()
    cfg, raw, csv_1000a = _genesis_root(tmp_path, {"Deutschland": nat, FLENSBURG: gem, KIEL: gem})
    # Repeat the national 4-column group with other numbers: same label twice.
    lines = csv_1000a.read_text(encoding="utf-8").splitlines()
    for i, ln in enumerate(lines):
        cells = ln.split(";")
        if len(cells) > 6:
            group = cells[2:6]
            if cells[0] in ("Insgesamt", "Männlich", "Weiblich") and group[0].isdigit():
                group = [str(int(group[0]) + 1)] + group[1:]
            lines[i] = ";".join(cells[:6] + group + cells[6:])
    csv_1000a.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(NationalAgeVectorError, match=r"2 'Deutschland' count column"):
        ages_stage._load_nat(cfg)
    good, out = _preflight(monkeypatch, raw, capsys)
    assert not good
    assert "2 'Deutschland' count column" in out


def _national_cell(value: str):
    def edit(cells):
        cells[2] = value
        return cells
    return edit


BAD_AGE0 = {
    "removed_row": lambda cells: None,
    "X": _national_cell("X"),
    "empty": _national_cell(""),
    "dash": _national_cell("-"),
    "en_dash": _national_cell("–"),
    "negative": _national_cell("-5"),
    "nan": _national_cell("nan"),
    "overflow": _national_cell("9" * 400),
}


@pytest.mark.parametrize("case", list(BAD_AGE0))
def test_invalid_national_count_is_refused_with_age_and_source(tmp_path, monkeypatch, capsys, case):
    nat, gem = _national_counts(), _gemeinde()
    cfg, raw, csv_1000a = _genesis_root(tmp_path, {"Deutschland": nat, FLENSBURG: gem, KIEL: gem})
    _edit_total_row(csv_1000a, "Unter 1 Jahr", BAD_AGE0[case])

    with pytest.raises(NationalAgeVectorError) as info:
        ages_stage._load_nat(cfg)
    msg = str(info.value)
    assert "age 0" in msg and str(csv_1000a) in msg
    assert "age 1 " not in msg and "age 1:" not in msg      # only the offending age is named
    good, out = _preflight(monkeypatch, raw, capsys)
    assert not good
    assert "age 0" in out


def test_literal_zero_is_a_valid_national_count(tmp_path, monkeypatch, capsys):
    nat, gem = _national_counts(), _gemeinde()
    cfg, raw, csv_1000a = _genesis_root(tmp_path, {"Deutschland": nat, FLENSBURG: gem, KIEL: gem})
    _edit_total_row(csv_1000a, "Unter 1 Jahr", _national_cell("0"))

    got = ages_stage._load_nat(cfg)

    assert got[0] == 0.0
    assert got.sum() == sum(nat) - nat[0]
    good, out = _preflight(monkeypatch, raw, capsys)
    assert good, out


def test_duplicate_age_row_is_refused(tmp_path):
    nat, gem = _national_counts(), _gemeinde()
    cfg, _, csv_1000a = _genesis_root(tmp_path, {"Deutschland": nat, FLENSBURG: gem, KIEL: gem})
    lines = csv_1000a.read_text(encoding="utf-8").splitlines()
    idx = next(i for i, ln in enumerate(lines) if ln.startswith("Insgesamt;5 Jahre;"))
    lines.insert(idx + 1, lines[idx])
    csv_1000a.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(NationalAgeVectorError, match=r"age 5: 2 rows"):
        ages_stage._load_nat(cfg)


def test_preflight_only_warns_when_a_manual_vector_is_present(tmp_path, monkeypatch, capsys):
    """With national_age_vector.csv the fallback is not used: a bad national column is
    reported, but it does not block the run."""
    gem = _gemeinde()
    _, raw, _ = _genesis_root(tmp_path, {FLENSBURG: gem, KIEL: gem, STATE: [1000] * 101})
    _write_vector_csv(raw / "national_age_vector.csv", _national_counts())

    good, out = _preflight(monkeypatch, raw, capsys)
    assert good, out
    assert "WARN" in out and "no 'Deutschland' count column" in out


def test_parser_uses_only_the_standard_library():
    """verify_raw_data.py imports the parser and must run without the project venv."""
    import ast
    import sys

    src = Path(read_national_age_vector.__code__.co_filename).read_text(encoding="utf-8")
    mods = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    assert mods <= set(sys.stdlib_module_names), mods - set(sys.stdlib_module_names)
