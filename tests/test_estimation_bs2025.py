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
