"""A regional acceptance must not weaken the annual publication guard."""

import numpy as np
import pandas as pd
import pytest

from cleancensus.estimation import bs2025, households as h


def test_stale_evidence_cannot_be_reused(tmp_path, monkeypatch):
    source = tmp_path / "enumeration.csv"
    source.write_text("a,0")
    monkeypatch.setattr(bs2025, "REVIEWED", {source.name: h.sha256(source)})
    source.write_text("b,0")
    with pytest.raises(ValueError, match="Unreviewed regional input"):
        bs2025.receipt(tmp_path)


def test_rejects_another_blocker_or_unassigned_residents():
    meta = dict(year=2025, reference_date="2025-12-31", method="district_calibration",
                coverage_status="regional", territory_status="modelled", release_status="draft",
                release_blockers=["modelled_geography"],
                conflicts=dict(unassigned_ars=[], unresolved_cells=0, unresolved_persons=0))
    bs2025.check_scope(meta)
    for change in [
        {"year": 2026}, {"release_status": "checked"}, {"release_blockers": []},
        {"release_blockers": ["modelled_geography", "imputed_profile"]},
        {"conflict_status": "open"}, {"coverage_status": "partial"},
        {"conflicts": {**meta["conflicts"], "unresolved_persons": 1}},
    ]:
        with pytest.raises(ValueError):
            bs2025.check_scope(meta | change)


def test_checks_every_control_even_for_small_residuals():
    controls = pd.Index(["a", "b"])
    bs2025.check_residuals(controls, pd.Series([1e-8, 0], index=controls))
    for errors in [pd.Series([0.], index=["a"]), pd.Series([0, 0], index=["b", "b"]),
                   pd.Series([0, np.nan], index=controls), pd.Series([0, 0.1], index=controls)]:
        with pytest.raises(ValueError):
            bs2025.check_residuals(controls, errors)


def test_both_geographies_match_and_external_cells_stay_out():
    counts = dict(housing=35, sliver=1, external=3, building=5, later=4, mixed=1)
    rows = pd.DataFrame({"decision": np.repeat(list(counts), list(counts.values()))})
    rows["model"] = "031010000000"
    rows["target"] = rows.model
    rows.loc[rows.decision.eq("housing"), "target"] = "031020000000"
    rows.loc[rows.decision.eq("external"), "target"] = "150835053320"
    rows["old"] = rows.target
    grid = pd.DataFrame({h.ARS: rows.target[~rows.decision.eq("external")]})
    bs2025.check_geography(rows, grid)
    for change in [rows[["target"]].rename(columns={"target": h.ARS}),
                   grid.iloc[1:], grid.assign(**{h.ARS: "031010000000"})]:
        with pytest.raises(ValueError):
            bs2025.check_geography(rows, change)


def test_receipt_checks_the_whole_archive(tmp_path, monkeypatch):
    import json

    clean = tmp_path / "clean"
    clean.mkdir()
    (tmp_path / "audit").mkdir()
    counts = dict(housing=35, sliver=1, external=3, building=5, later=4, mixed=1)
    rows = pd.DataFrame({"decision": np.repeat(list(counts), list(counts.values()))})
    rows["cell_id"] = "cell_" + rows.index.astype(str)
    rows["target"] = rows["old"] = "031010000000"
    rows.to_csv(tmp_path / "decisions.csv", index=False)
    monkeypatch.setattr(bs2025, "DECISIONS", h.sha256(tmp_path / "decisions.csv"))
    grid = pd.DataFrame({h.CELL: rows.cell_id[rows.decision.ne("external")],
                         h.ARS: "031010000000", h.POP: 1., "dwellings": 1., "profile_method": "reference"})
    grid.loc[0, "profile_method"] = "borrowed"
    monkeypatch.setattr(bs2025, "IMPUTED_CELL", "cell_0")
    monkeypatch.setattr(bs2025, "GEOMETRIC", {"cell_1": "031010000000"})
    monkeypatch.setattr(bs2025, "TOTALS", (len(grid), 1, len(grid), len(grid)))
    grid.to_parquet(clean / "cells_100m.parquet")
    pd.DataFrame({"n": [2]}, index=["A"]).to_parquet(clean / "household_controls.parquet")
    for name in [*(f"{key}.parquet" for key in bs2025.FILES), "balance.csv", "controls.csv"]:
        (clean / name).touch()
    (tmp_path / "enumeration.csv").write_text("control_id,error\nA,0\n")
    (tmp_path / "scores.csv").write_text("mae\n32.97\n")
    meta = dict(year=2025, reference_date="2025-12-31", method="district_calibration",
                coverage_status="regional", territory_status="modelled", release_status="draft",
                release_blockers=["modelled_geography"], household_controls=1, family_warnings=0,
                conflicts=dict(unassigned_ars=[], unresolved_cells=0, unresolved_persons=0),
                inputs_sha256={"decisions.csv": bs2025.DECISIONS},
                reference_candidate={"sha256": bs2025.REFERENCE}, district_goal="E")
    audit = dict(controls=1, controls_with_age_gap=0, fine_targets=6290, exported_targets=3842,
                 **dict.fromkeys(bs2025.ERRORS, 0))

    def seal():
        meta["outputs_sha256"] = {p.name: h.sha256(p) for p in clean.iterdir() if p.name != "manifest.json"}
        (clean / "manifest.json").write_text(json.dumps(meta))
        audit["manifest_sha256"] = h.sha256(clean / "manifest.json")
        (tmp_path / "audit/summary.json").write_text(json.dumps(audit))
        monkeypatch.setattr(bs2025, "REVIEWED", {k: h.sha256(tmp_path / k) for k in bs2025.REVIEWED})

    seal()
    receipt = bs2025.receipt(tmp_path)
    assert receipt["conflict_status"] == "not_recorded"
    assert receipt["imputed_profile"] == {"cell_id": "cell_0", "persons": 1.0}
    assert receipt["national_release"] is False
    (clean / "balance.csv").write_text("stale")
    with pytest.raises(ValueError, match="Stale output"):
        bs2025.receipt(tmp_path)

    for changes, error in [({h.ARS: "031020000000"}, "municipal"), ({"profile_method": "reference"}, "profile")]:
        grid.assign(**changes).to_parquet(clean / "cells_100m.parquet")
        seal()
        with pytest.raises(ValueError, match=error):
            bs2025.receipt(tmp_path)
    grid.to_parquet(clean / "cells_100m.parquet")
    (tmp_path / "enumeration.csv").write_text("control_id,error\nB,0\n")
    seal()
    with pytest.raises(ValueError, match="enumeration"):
        bs2025.receipt(tmp_path)
    (tmp_path / "enumeration.csv").write_text("control_id,error\nA,0\n")
    audit["fine_targets"] -= 1
    seal()
    with pytest.raises(ValueError, match="Regional audit"):
        bs2025.receipt(tmp_path)
    meta["release_status"] = "checked"
    seal()
    with pytest.raises(ValueError, match="status"):
        bs2025.receipt(tmp_path)
