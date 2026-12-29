import json
from shutil import copytree

import pandas as pd
import pytest

from cleancensus.estimation import conservative as c
from cleancensus.estimation.households import ARS, CELL, HH_ADJ_100, OUTSIDE, PARENT, POP, RESIDENTS, sha256
from test_estimation_integration import CITY, FREE, _run, study


def evidence(study):
    root = study / "results/update-2025"
    folder = root / "territory-conservative"
    copytree(root / "territory", folder)
    (folder / "supplement.csv").write_text("source,level,old,new,kind,name,legal,effective,cell_id\n")
    (folder / "evidence.csv").write_text("cell_id,effective,ars,source\n")
    (folder / "residential.csv").write_text(
        "cell_id,center_ars,target_ars,kind,source\n"
        f"k,{FREE},{CITY},dated,parcel A\n"
        f"l,{FREE},031590019019,outside,parcel B\n")
    files = {f.name: sha256(f) for f in folder.iterdir()}
    audit = {key: sha256(folder / key) for key in ("../../inputs/v9_100m_complete.parquet",
                                                 "../../S01/geography.csv")}
    (folder / "sources.json").write_text(json.dumps({
        "date": "2025-12-31", "sha256": files, "audit_sha256": audit}))
    return folder


def test_conservative_run_stays_on_hold_and_accounts_for_all_cells(study):
    evidence(study)
    out, info = _run(study, "cohort", "model", "--conservative")
    assert info["release_status"] == "draft"
    assert "modelled_geography" in info["release_blockers"]
    cells = pd.read_parquet(out / "cells_100m.parquet").set_index(CELL)
    excluded = pd.read_parquet(out / "excluded_2022.parquet").set_index(CELL)
    assert cells.loc["k", ARS] == CITY
    assert excluded.loc["l", "reason"] == "model_outside_region"
    assert set(cells.index).isdisjoint(excluded.index)
    assert len(cells) + len(excluded) == 13
    assert info["coverage"]["model_outside_cells"] == 1
    assert info["max_abs_error"] < 1e-6
    assert "residential.csv" in info["outputs_sha256"]


def test_changed_evidence_is_rejected(study):
    folder = evidence(study)
    (folder / "residential.csv").write_text("changed")
    with pytest.raises(ValueError, match="checksum"):
        _run(study, "cohort", "broken", "--conservative")


def test_no_overwriting_valid_keys_or_reusing_cells():
    x = pd.DataFrame({CELL: ["a", "b"], "target_ars": [CITY, FREE],
                      "partial": False, "unresolved": False})
    row = pd.DataFrame([dict(cell_id="a", center_ars=CITY, target_ars=CITY, kind="dated", source="A")])
    for bad in (row, pd.concat([row, row]), row.assign(cell_id="b"), row.assign(kind="outside")):
        with pytest.raises(ValueError):
            c.assign(x.copy(), bad, [FREE], [CITY])


def test_profile_uses_frozen_support_and_never_crosses_a_municipal_boundary():
    x = pd.DataFrame({CELL: list("abcdef"), ARS: ["a"] * 5 + ["b"],
                      PARENT: list("ppqppp"), POP: [4., 3., 8., 2., 4., 2.],
                      RESIDENTS: [4., 3., 8., 2., 3., 2.], OUTSIDE: [0., 0., 0., 0., 3., 0.],
                      HH_ADJ_100: [2., 0., 8., 0., 0., 0.]})
    test, report = c.profiles(x, {"b", "f"})
    assert test[HH_ADJ_100].tolist() == pytest.approx([2., 1.5, 8., 0., 0., 0.])
    assert x.loc[1, HH_ADJ_100] == 0
    assert x.loc[4, OUTSIDE] == 3 and test.loc[4, OUTSIDE] == 4
    assert set(report.loc[report.profile.eq("imputed"), CELL]) == {"b"}
    assert set(report.loc[report.profile.eq("open"), CELL]) == {"d", "f"}
