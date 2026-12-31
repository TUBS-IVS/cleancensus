"""Issue a scoped eqasim input receipt for the reviewed Braunschweig 2025 export."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from cleancensus.config import CLEANCENSUS_2022

from . import households as h

# The 49 housing decisions and the earlier geometric corrections are separate.
REFERENCE = "90c3ce69763f7e92be5a7dc3faa37a7f6db13646ab96a5ccb16f2bbc1d37e5a6"
TOTALS = (45359, 113, 1133421, 617926)
IMPUTED_CELL = "CRS3035RES100mN3280500E4346800"
GEOMETRIC = {
    "CRS3035RES100mN3215200E4340500": "031585402016",
    "CRS3035RES100mN3221600E4338300": "031585402011",
    "CRS3035RES100mN3237900E4361500": "031010000000",
    "CRS3035RES100mN3252100E4357500": "031515406016",
    "CRS3035RES100mN3272000E4355700": "031515407035",
    "CRS3035RES100mN3277800E4353600": "031515407033",
    "CRS3035RES100mN3246500E4328600": "031570002002",
}
OUTSIDE = "CRS3035RES100mN3221300E4333300"
DECISIONS = "d995288e391eac548a083192d69cd4fa1770f3a4f6229ad28debf71fc9f67fe9"
# The independent enumeration is keyed by control ID, which can survive a refit.
# A different grid, enumeration or register comparison requires a new review.
REVIEWED = {
    "clean/manifest.json": "3d55c823739ab61b94fb4b1801b02562af16515da83bd302bb18dafbe01576a1",
    "audit/summary.json": "1306df3eff0c97dc2ff70600e7124b15771d4d576d969e110df6b593d63feff3",
    "enumeration.csv": "aa9d34c5e15c21e7b7bf4a4805fc3f33a7d006cd960349a8de73d78415862ded",
    "scores.csv": "96690c45884fe0c8332269454f17f9c3749c31fcba21c53f76f330c0896b9179",
}
ERRORS = ("max_parent_error", "100m_derived_error", "1km_derived_error",
          "population_max_error", "dwellings_max_error", "max_fine_error",
          "max_export_error", "max_control_error", "max_control_age_error", "max_pool_age_error")
FILES = ("cells_100m", "cells_1km", "control_keys", "household_controls",
         "pooled_controls", "with_minors_soft")


def check_scope(meta):
    """Check the archived declarations separately from the cell-level evidence."""
    conflicts = meta["conflicts"]
    if (meta["year"] != 2025 or meta["reference_date"] != "2025-12-31"
            or meta.get("baseline_version") != CLEANCENSUS_2022
            or meta.get("household_anchor") != "anchored-change"
            or meta["method"] != "district_calibration"
            or meta["coverage_status"] != "regional" or meta["territory_status"] != "modelled"
            or meta["release_status"] != "draft" or meta["release_blockers"] != ["modelled_geography"]
            or ("conflict_status" in meta and meta["conflict_status"] != "clear")
            or conflicts["unassigned_ars"] != [] or conflicts["unresolved_cells"] != 0
            or conflicts["unresolved_persons"] != 0):
        raise ValueError("Unexpected status or conflicts in BS 2025 export")


def check_residuals(controls, errors):
    if (not controls.is_unique or not errors.index.is_unique or controls.empty
            or not controls.sort_values().equals(errors.index.sort_values())
            or not errors.abs().lt(1e-6).fillna(False).all()):
        raise ValueError("Incomplete or infeasible household enumeration")


def check_geography(rows, grid):
    outside = rows.decision.eq("external")
    expected = rows.target[~outside]
    if (not grid.index.is_unique or not rows.index.is_unique
            or rows.decision.value_counts(dropna=False).to_dict()
            != dict(housing=35, sliver=1, external=3, building=5, later=4, mixed=1)
            or not grid[h.ARS].reindex(expected.index).equals(expected)
            or grid.index.intersection(rows.index[outside]).size
            or not rows.target[outside].eq(rows.old[outside]).all()):
        raise ValueError("Grid differs from reviewed municipal assignments")


def receipt(folder):
    """Bind the independent audit and household residuals to one immutable export."""
    for name, digest in REVIEWED.items():
        if h.sha256(folder / name) != digest:
            raise ValueError(f"Unreviewed regional input: {name}")
    clean = folder / "clean"
    meta = json.loads((clean / "manifest.json").read_bytes())
    check_scope(meta)
    for name in [*(f"{key}.parquet" for key in FILES), "balance.csv", "controls.csv"]:
        if h.sha256(clean / name) != meta["outputs_sha256"][name]:
            raise ValueError(f"Stale output: {name}")
    decisions = folder / "decisions.csv"
    if h.sha256(decisions) != DECISIONS or meta["inputs_sha256"]["decisions.csv"] != DECISIONS:
        raise ValueError("Unreviewed geography")
    rows = pd.read_csv(decisions, dtype=str).set_index("cell_id", verify_integrity=True)
    grid = pd.read_parquet(clean / "cells_100m.parquet",
                           columns=[h.CELL, h.ARS, h.POP, "dwellings", "profile_method"]).set_index(h.CELL)
    check_geography(rows, grid)
    if OUTSIDE in grid.index or grid[h.ARS].reindex(GEOMETRIC).to_dict() != GEOMETRIC:
        raise ValueError("Unexpected geometric municipal assignment")
    borrowed = grid.index[grid.profile_method.eq("borrowed")]
    if (borrowed.tolist() != [IMPUTED_CELL] or meta["reference_candidate"]["sha256"] != REFERENCE
            or meta["district_goal"] != "E"):
        raise ValueError("Unexpected household profile, census reference or district goal")
    audit = json.loads((folder / "audit/summary.json").read_bytes())
    source = REVIEWED["clean/manifest.json"]
    controls = pd.read_parquet(clean / "household_controls.parquet").index
    errors = pd.read_csv(folder / "enumeration.csv", index_col="control_id").error
    check_residuals(controls, errors)
    if (audit["manifest_sha256"] != source or audit["controls"] != len(controls)
            or len(controls) != meta["household_controls"] or audit["controls_with_age_gap"] != 0
            or audit["fine_targets"] != 6290 or audit["exported_targets"] != 3842
            or not all(0 <= audit[k] < 1e-6 for k in ERRORS)
            or (len(grid), grid[h.ARS].nunique()) != TOTALS[:2] or grid.index.hasnans or grid.isna().any().any()
            or not np.allclose(grid[[h.POP, "dwellings"]].sum(), TOTALS[2:], rtol=0, atol=1e-6)):
        raise ValueError("Regional audit does not match the reviewed export")
    return dict(scope="eqasim-bs/2025", source_manifest_sha256=source,
                decisions_sha256=DECISIONS, geography="modelled", national_release=False,
                conflict_status=meta.get("conflict_status", "not_recorded"),
                reference_2022_sha256=REFERENCE, baseline_version=meta["baseline_version"],
                household_anchor=meta["household_anchor"],
                limitations=["modelled_geography", "imputed_profile", "external_preparation"],
                imputed_profile=dict(cell_id=IMPUTED_CELL, persons=float(grid.at[IMPUTED_CELL, h.POP])),
                controls=len(controls), family_warnings=meta["family_warnings"],
                evidence_sha256={k: v for k, v in REVIEWED.items() if k != "clean/manifest.json"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(receipt(parser.parse_args().folder), indent=2, allow_nan=False))
