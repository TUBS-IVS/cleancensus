"""National age vector for the ages stage: a supplied CSV is kept, otherwise it is derived.

``ages_stage._load_nat`` first looks for ``national_age_vector.csv`` (the notebook-era input,
table 1000A-1008 copied by hand). If none exists it falls back to the "Deutschland" column of
the GENESIS 1000A-2027 table that the gender stage already needs. The fallback must give the
same vector, bit for bit, as a correctly written CSV of the same numbers, so that switching
between the two never changes a result.
"""
from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from cleancensus import ages_stage
from cleancensus.ages_stage import load_national_single_years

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
