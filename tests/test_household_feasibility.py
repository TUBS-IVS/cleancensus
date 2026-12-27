"""Keep published counts distinct from harmonized household sizes."""

import pandas as pd
import pytest

from cleancensus.household_feasibility import CELL, PARENT, audit_household_targets
from cleancensus.plausibility import HH_ADJ, POP, SIZE_COLS
from cleancensus.vacancy import DWG_ADJ_100


def targets():
    return pd.DataFrame({
        CELL: ["A", "B"], PARENT: ["X", "X"], POP: [10, 0], HH_ADJ: [2, 0],
        **{name: [count, 0] for name, count in zip(SIZE_COLS, [0, 0, 0, 0, 0, 2])},
        DWG_ADJ_100.removesuffix("_adj"): [1, 0],
    })


def published(sizes):
    return pd.DataFrame({
        CELL: ["A"], "population_0": [11], "households_0": [2], "household_size_avg_0": [None],
        **{f"household_size_group_{i}": [n] for i, n in enumerate(sizes, 1)},
    })


def test_observed_is_not_imputed():
    cells = targets().iloc[::-1]
    result = audit_household_targets(cells, published([0, None, 1, None, None, None]))
    a, b = result.set_index(CELL).loc[["A", "B"]].to_dict("records")
    assert a["observed_population"] == 11 and a["target_population"] == 10
    assert pd.isna(a["observed_mean_size"]) and pd.isna(b["observed_population"])
    assert a["observed_size_1"] == 0 and a["observed_size_3"] == 1
    assert pd.isna(a["observed_size_2"]) and pd.isna(a["observed_size_6"])
    assert a["target_size_6"] == 2
    assert pd.isna(a["observed_class_gap"])
    assert a["observed_missing_sizes"] == 4 and a["observed_class_sum"] == 1
    assert a["observed_min_persons"] == 3 and a["observed_bound"] == "partial"
    assert pd.isna(b["observed_min_persons"]) and b["observed_bound"] == "unknown"
    assert a["households_over_dwellings"] and pd.isna(b["households_over_dwellings"])


def test_lower_bound_open_class():
    row = audit_household_targets(targets(), published([0, 0, 0, 0, 0, 2])).iloc[0]
    assert row.observed_min_persons == row.target_min_persons == 12
    assert row.observed_min_persons_gap == 1 and row.target_min_persons_gap == 2
    assert row.observed_class_gap == 0
    assert row.observed_bound == "complete"
    assert row.observed_population == 11 and row.target_population == 10


@pytest.mark.parametrize("source", ["targets", "observations"])
def test_duplicate_cell_keys_fail(source):
    cells = targets()
    raw = published([0] * 6)
    if source == "targets":
        cells[CELL] = "A"
    else:
        raw = pd.concat([raw, raw])
    with pytest.raises(ValueError, match="duplicate"):
        audit_household_targets(cells, raw)


def integer_controls(cells, ids):
    controls = pd.DataFrame(index=pd.Index(ids[::-1], name="ZENSUS100m"))
    for name in [HH_ADJ, *SIZE_COLS]:
        controls[name.replace("-", "_") + "_ZENSUS100m"] = cells[name].to_numpy()[::-1]
    for sex in ("M", "F"):
        for age in ("0_9", "10_14", "15_17", "18_19", "20_29", "30_39", "40_49",
                    "50_59", "60_69", "70_79", "80_plus"):
            controls[f"{sex}_AGE_{age}_agg_ZENSUS100m"] = 0
    controls["F_AGE_80_plus_agg_ZENSUS100m"] = [0, 9]
    return controls


def test_export_scopes_by_controls_and_keeps_parent_evidence_separate(tmp_path, monkeypatch):
    from tools.check_household_feasibility import run

    cells = targets()
    ids = ["CRS3035RES100mN1000E2000", "CRS3035RES100mN1100E2000"]
    parent = "CRS3035RES1000mN1000E2000"
    cells[CELL] = ids
    cells[PARENT] = parent
    cells[POP] = [10.5, 0]
    extra = cells.iloc[[0]].assign(GITTER_ID_100m="CRS3035RES100mN1200E2000")
    pd.concat([cells, extra]).to_parquet(tmp_path / "cells.parquet", index=False)
    pd.DataFrame({
        PARENT: [parent], "Insgesamt_Wohnungen_Wohnungen_nach_Zahl_der_Raeume_1km-Gitter": [4]
    }).to_parquet(tmp_path / "parents.parquet")
    controls = integer_controls(cells, ids)
    controls.to_parquet(tmp_path / "controls.parquet")

    for level, offset, households in [("100m", 50, 2), ("1km", 500, 5)]:
        folder = tmp_path / level
        folder.mkdir()
        # A z22 null in a size row represents the source table's published dash.
        values = published([None, 0, 0, 0, 0, 2]).drop(columns=CELL)
        values["households_0"] = households
        for name in values:
            pd.DataFrame({"x": 2000 + offset, "y": 1000 + offset,
                          "value": values[name]}).to_parquet(folder / f"{name}.parquet")

    args = (tmp_path / "cells.parquet", tmp_path / "parents.parquet",
            tmp_path / "controls.parquet", tmp_path, tmp_path / "out")
    args[-1].mkdir()
    staging = args[-1] / "household_targets_100m.tmp.parquet"
    staging.write_bytes(b"existing file")
    run(*args)
    assert staging.read_bytes() == b"existing file"
    exported = pd.read_parquet(tmp_path / "out/household_targets_100m.parquet").set_index("ZENSUS100m")
    assert set(exported.index) == set(ids)
    assert exported.loc[ids[0], "rounded_population"] == 9
    assert exported.loc[ids[0], "target_population"] == 10.5
    assert pd.isna(exported.loc[ids[1], "observed_size_6"])
    assert exported.loc[ids[0], "observed_size_1"] == 0
    square, = pd.read_parquet(tmp_path / "out/household_targets_1km.parquet").itertuples()
    assert square.observed_households == 5 and square.households_over_dwellings
    assert square.observed_size_1 == 0 and square.observed_bound == "complete"
    assert square.cells == 2 and square.excluded_input_cells == 1
    assert square.cell_observed_households == 2 and square.cell_observed_missing_sizes == 6
    assert square.cell_observed_min_persons == 12 and square.cell_observed_bound == "partial"
    assert square.target_population == 10.5 and square.rounded_population == 9

    assert square.observed_class_gap == -3 and square.rounded_min_persons_gap == 3

    controls.iloc[:, 0] = 4
    controls.to_parquet(args[2])
    files = [args[-1] / f"household_targets_{level}.parquet" for level in ("100m", "1km")]
    original = [p.read_bytes() for p in files]
    write = pd.DataFrame.to_parquet

    def fail_second(frame, path, **kwargs):
        if path.name == files[1].name:
            raise OSError("second report")
        write(frame, path, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(pd.DataFrame, "to_parquet", fail_second)
        with pytest.raises(OSError, match="second report"):
            run(*args)
    assert [p.read_bytes() for p in files] == original

    path = tmp_path / "100m/population_0.parquet"
    pd.concat([pd.read_parquet(path)] * 2).to_parquet(path)
    with pytest.raises(ValueError, match="duplicate"):
        run(*args)


def test_partial_evidence_can_prove_shortage_but_not_sufficiency():
    raw = published([None, 0, 0, 0, 0, 2])
    row = audit_household_targets(targets(), raw).iloc[0]
    assert row.observed_min_persons_gap == 1
    assert pd.isna(row.observed_class_gap)
    raw["population_0"] = 20
    assert pd.isna(audit_household_targets(targets(), raw).iloc[0].observed_min_persons_gap)


def test_invalid_age_counts_cannot_cancel_out_in_population(tmp_path):
    from tools.check_household_feasibility import read_controls

    data = integer_controls(targets(), ["A", "B"])
    data["M_AGE_0_9_agg_ZENSUS100m"] = 1
    data["F_AGE_80_plus_agg_ZENSUS100m"] = -1
    data.to_parquet(tmp_path / "controls.parquet")
    with pytest.raises(ValueError, match="nonnegative"):
        read_controls(tmp_path / "controls.parquet")


@pytest.mark.parametrize("dtype", ["float64", "float32"])
def test_square_household_sum_preserves_cell_precision(dtype):
    from cleancensus.household_feasibility import ROOMS, summarize_squares

    cells = targets()
    cells[HH_ADJ] = pd.Series([64, 0.1], dtype="float32")
    cells[SIZE_COLS[-1]] = cells[HH_ADJ]
    cells[SIZE_COLS] = cells[SIZE_COLS].astype(dtype)
    audit = audit_household_targets(cells, published([0] * 6))
    parents = pd.DataFrame({PARENT: ["X"], ROOMS[PARENT]: [65]})
    observed = published([0] * 6).rename(columns={CELL: PARENT})
    observed[PARENT] = "X"

    square = summarize_squares(audit, parents, observed).iloc[0]

    assert float(square.target_households) == 64 + float(cells.loc[1, HH_ADJ])
    assert square.target_class_sum - square.target_households == square.target_class_gap == 0
    pd.testing.assert_series_equal(audit.target_households, cells[HH_ADJ], check_names=False)


def test_unsigned_source_and_controls_can_have_negative_gaps(tmp_path):
    from cleancensus.household_feasibility import add_rounded_targets
    from tools.check_household_feasibility import read_controls

    cells = targets()
    cells[HH_ADJ] = [3, 0]
    cells[SIZE_COLS[-1]] = [1, 0]
    cells = cells.astype({name: "uint16" for name in [POP, HH_ADJ, *SIZE_COLS]})
    path = tmp_path / "controls.parquet"
    integer_controls(cells, cells[CELL].tolist()).astype("uint16").to_parquet(path)
    audit = audit_household_targets(cells, published([0] * 6))
    row = add_rounded_targets(audit, read_controls(path)).iloc[0]
    assert row.rounded_class_gap == row.target_class_gap == -2
    assert row.rounded_min_persons_gap == -3 and row.target_min_persons_gap == -4


@pytest.mark.parametrize("level", ["100m", "1km"])
def test_rejects_input_collisions_before_writing_either_report(tmp_path, level):
    from tools.check_household_feasibility import run

    controls = tmp_path / f"household_targets_{level}.parquet"
    controls.write_bytes(b"untouched")
    with pytest.raises(ValueError, match="overwrite"):
        run(tmp_path / "cells", tmp_path / "parents", controls, tmp_path, tmp_path)
    assert controls.read_bytes() == b"untouched"
    assert list(tmp_path.iterdir()) == [controls]


def test_unused_square_category_is_not_an_observation():
    from cleancensus.household_feasibility import ROOMS, summarize_squares

    cells = targets()
    cells[PARENT] = pd.Categorical(["X", "Y"])
    audit = audit_household_targets(cells.iloc[:1], published([0] * 6))
    parents = pd.DataFrame({PARENT: ["X", "Y"], ROOMS[PARENT]: [3, 4]})
    observed = published([0] * 6).rename(columns={CELL: PARENT})
    observed[PARENT] = "X"
    assert summarize_squares(audit, parents, observed)[PARENT].tolist() == ["X"]


def test_filled_dwelling_zero_does_not_prove_a_conflict():
    cells = targets()
    cells[DWG_ADJ_100.removesuffix("_adj")] = 0
    result = audit_household_targets(cells, published([0, 0, 0, 0, 0, 2]))
    assert result.loc[0, "room_table_dwellings"] == 0
    assert pd.isna(result.loc[0, "households_over_dwellings"])
