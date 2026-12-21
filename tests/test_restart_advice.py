"""Advice for a missing GENESIS CSV depends on national_age_vector.csv (review R1-11).

Without the manual vector the ages stage derives the national age vector from the
GENESIS table, so only merge and totals can run. With it, ages and gemeinde can run too
and only gender needs the CSV. Both tools must say which case applies.
"""
from __future__ import annotations

import pytest

from tests.test_download_raw_data import _run, env  # noqa: F401 - fixture
from tests.test_national_age_vector import _verify_raw_data, _write_vector_csv, _national_counts

GENESIS = "1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv"


@pytest.mark.parametrize("vector", [False, True], ids=["no_vector", "manual_vector"])
def test_verify_raw_data_advice(tmp_path, monkeypatch, capsys, vector):
    mod = _verify_raw_data()
    raw = tmp_path / "raw"
    (raw / "genesis").mkdir(parents=True)
    if vector:
        _write_vector_csv(raw / "national_age_vector.csv", _national_counts())
    monkeypatch.setattr(mod, "RAW", raw)
    for name in ("check_destatis", "check_vg250", "check_regiostar"):
        monkeypatch.setattr(mod, name, lambda: True)

    assert mod.main() == 1
    out = capsys.readouterr().out
    if vector:
        assert "merge, totals, ages and gemeinde can run now" in out
        assert "Only merge and totals" not in out
    else:
        assert "Only merge and totals can run now" in out
        assert "national_age_vector.csv" in out
        assert "ages and gemeinde can run now" not in out


@pytest.mark.parametrize("vector", [False, True], ids=["no_vector", "manual_vector"])
def test_download_script_advice(env, vector):  # noqa: F811
    _, raw, environ = env
    if vector:
        raw.mkdir(parents=True)
        _write_vector_csv(raw / "national_age_vector.csv", _national_counts())
    code, out = _run(environ)
    assert code == 0, out
    assert "STILL MANUAL" in out
    if vector:
        assert "merge, totals, ages and gemeinde can run without it" in out
    else:
        assert "only merge and totals can run without it" in out
        assert "national age vector" in out


def test_download_script_with_genesis_present(env):  # noqa: F811
    _, raw, environ = env
    (raw / "genesis").mkdir(parents=True)
    (raw / "genesis" / GENESIS).write_text("x\n")
    code, out = _run(environ)
    assert code == 0
    assert "STILL MANUAL" not in out
    assert "GENESIS 1000A-2027 CSV present" in out
