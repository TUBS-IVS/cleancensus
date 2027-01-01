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
TOTALS = (44176, 113, 1133421, 617926)
DISTRICT_GOAL = "census_share_times_register_share_ratio_2024_to_2022_plus_existing_new_housing_allocation"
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
# Reviewed, but without residents in the census and without new housing since.
EMPTY = ("CRS3035RES100mN3251300E4386100",)
DECISIONS = "d995288e391eac548a083192d69cd4fa1770f3a4f6229ad28debf71fc9f67fe9"
# The independent enumeration is keyed by control ID, which can survive a refit.
# A different grid, enumeration or register comparison requires a new review.
REVIEWED = {
    "clean/manifest.json": "fc4e2a532d50663859e02ac3ae9cdaee048918ea508c7a1a19e293b0952101e7",
    "audit/summary.json": "5a1687e6efd52fae34b6c1723f105e591b494c4380b35c5b9b062914f4a082b4",
    "enumeration.csv": "ce8582f0af3bb9c0e057e8be58a4945dab2c6b95b180b4304c63f7a944deef1a",
    "scores.csv": "caa8b7c842800b8eea23c4484545aded683a3245a462278896a1c444f2da2963",
    "goals.csv": "5f203c385a3f7ed33a95a227d0322a26518a84f526e6e0250f9d7dfbe6e0ccd6",
    "k7.csv": "78029f07472decab9de06e1a9396f717d6a29a51fc29b7658affc3c6b1b8e8e2",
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
            or meta.get("conflict_status") != "clear" or meta.get("district_goal") != DISTRICT_GOAL
            or meta.get("height_correction") is not False or meta.get("anchored_2022") is not False
            or meta.get("districts") != 189 or meta.get("district_municipalities") != 7
            or meta.get("level_goal_E") != ["031530019019", "031580037037"]
            or conflicts["unassigned_ars"] != [] or conflicts["unresolved_cells"] != 0
            or conflicts["unresolved_persons"] != 0):
        raise ValueError("Unexpected status, district goal or conflicts in BS 2025 export")


def check_residuals(controls, errors):
    if (not controls.is_unique or not errors.index.is_unique or controls.empty
            or not controls.sort_values().equals(errors.index.sort_values())
            or not errors.abs().lt(1e-6).fillna(False).all()):
        raise ValueError("Incomplete or infeasible household enumeration")


def check_geography(rows, grid, empty=()):
    """The grid must follow the reviewed assignments. ``empty`` cells have no residents and are no part of it."""
    outside = rows.decision.eq("external")
    expected = rows.target[~outside & ~rows.index.isin(empty)]
    if (not grid.index.is_unique or not rows.index.is_unique
            or rows.decision.value_counts(dropna=False).to_dict()
            != dict(housing=35, sliver=1, external=3, building=5, later=4, mixed=1)
            or not grid[h.ARS].reindex(expected.index).equals(expected)
            or grid.index.intersection([*rows.index[outside], *empty]).size
            or not set(empty) <= set(rows.index[~outside])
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
    recorded = [digest for path, digest in meta["inputs_sha256"].items() if Path(path).name == decisions.name]
    if h.sha256(decisions) != DECISIONS or recorded != [DECISIONS]:
        raise ValueError("Unreviewed geography")
    rows = pd.read_csv(decisions, dtype=str).set_index("cell_id", verify_integrity=True)
    grid = pd.read_parquet(clean / "cells_100m.parquet",
                           columns=[h.CELL, h.ARS, h.POP, "dwellings", "profile_method"]).set_index(h.CELL)
    check_geography(rows, grid, EMPTY)
    if OUTSIDE in grid.index or grid[h.ARS].reindex(GEOMETRIC).to_dict() != GEOMETRIC:
        raise ValueError("Unexpected geometric municipal assignment")
    borrowed = grid.index[grid.profile_method.eq("borrowed")]
    if borrowed.tolist() != [IMPUTED_CELL] or meta["reference_candidate"]["sha256"] != REFERENCE:
        raise ValueError("Unexpected household profile or census reference")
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
                conflict_status=meta["conflict_status"], district_goal=meta["district_goal"],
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
