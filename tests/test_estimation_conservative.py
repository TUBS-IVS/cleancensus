import json
from shutil import copytree

import pandas as pd
import pytest
from openpyxl import load_workbook

from cleancensus.estimation import conservative as c
from cleancensus.estimation.households import (
    ARS, CELL, FAMILY, HH_ADJ_100, LIVING, OUTSIDE, PARENT, POP, REF, RESIDENTS, SENIOR, SIZE, sha256,
)
from cleancensus.stages import write_frame
from test_estimation_integration import CITY, FIT, FREE, _run, study


def evidence(study, current=FREE, extra=""):
    root = study / "results/update-2025"
    register = root / "annual/raw/2025/31122025_Auszug_GV.xlsx"
    book = load_workbook(register)
    book.active["F7"] = current[5:9]
    book.active["G7"] = current[9:]
    book.active.append(["60", "61", "03", "1", "59", "0019", "019", "Herzberg", 1, 10, 5, 5])
    book.save(register)
    book.close()
    folder = root / "territory-conservative"
    copytree(root / "territory", folder)
    transfer = (f"gazette,Gemeinde,{FREE},{current},1,Giebel,2024-01-01,2024-01-01,\n"
                if current != FREE else "")
    (folder / "supplement.csv").write_text(
        "source,level,old,new,kind,name,legal,effective,cell_id\n" + transfer)
    (folder / "evidence.csv").write_text("cell_id,effective,ars,source\n")
    (folder / "residential.csv").write_text(
        "cell_id,center_ars,target_ars,kind,source\n"
        f"k,{current},{CITY},dated,parcel A\n"
        f"l,{current},031590019019,outside,parcel B\n" + extra)
    files = {f.name: sha256(f) for f in folder.iterdir()}
    audit = {key: sha256(folder / key) for key in ("../../inputs/v9_100m_complete.parquet",
                                                 "../../S01/geography.csv")}
    (folder / "sources.json").write_text(json.dumps({
        "date": "2025-12-31", "sha256": files, "audit_sha256": audit}))
    return folder


@pytest.mark.parametrize("current", [FREE, "031519502502"])
def test_conservative_run_stays_on_hold_and_accounts_for_all_cells(study, current):
    evidence(study, current)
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


@pytest.mark.parametrize("recipient", ["a", "k"])
def test_imputed_profile_does_not_inflate_six_plus_evidence(study, recipient):
    grid = study / "results/inputs/v9_100m_complete.parquet"
    cells = pd.read_parquet(grid)
    cells.loc[cells[CELL].eq(recipient), [HH_ADJ_100, *SIZE, *LIVING, *FAMILY, *SENIOR]] = 0.
    donor = cells[CELL].eq("i")
    cells.loc[donor, [HH_ADJ_100, SIZE[-1], LIVING[0], FAMILY[0], SENIOR[2]]] = 1.
    cells.loc[donor, SIZE[0]] = 0.
    write_frame(cells, grid, FIT)
    evidence(study, extra=f"{recipient},{CITY},{CITY},profile,residential building\n")
    out, info = _run(study, "cohort", "profile", "--conservative")
    result = pd.read_parquet(out / "cells_100m.parquet").set_index(CELL)
    assert "imputed_profile" in info["release_blockers"]
    assert result.loc[recipient, REF + HH_ADJ_100] == 0
    assert result.loc[recipient, HH_ADJ_100] > 0
    assert result.loc[recipient, ARS] == CITY
    balance = pd.read_csv(out / "balance.csv", dtype={"ars": str}).set_index("ars")
    assert balance.loc[CITY, "open_size_households_v9"] == 1
    assert balance.loc[CITY, "open_size_residual_v9"] == 10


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
