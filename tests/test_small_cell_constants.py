"""The tool that measures the constants of the small-cell rules (tools/small_cell_constants.py).

Every test builds squares whose cells hide a known content and checks that the tool finds it again.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import small_cell_constants as scc  # noqa: E402

from cleancensus import expected_owners as rule  # noqa: E402
from cleancensus.building_types import DWELLINGS_PER_BUILDING  # noqa: E402

# What a hidden cell holds, by published residents: households, persons in private households, and how far the
# published residents are above the true ones.
HOUSEHOLDS = {3: 1.2, 4: 1.4, 5: 1.5, 6: 1.6, 7: 1.9, 9: 2.3, 12: 2.7}
PERSONS = {3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 9: 9, 12: 11}
TOO_HIGH = {3: 0.1, 4: 0.2, 5: 0.3, 6: 0.4, 7: 0.7, 9: 1.1, 12: 1.0}
CLASS_OF = {3: "3", 4: "4", 5: "5", 6: "6", 7: "7-8", 9: "9-10", 12: "11-12"}
PRIV = scc.PRIVATE_PERSONS
SMALL_UNIVERSES = {"households": scc.HH, "families": scc.FAMILIES, "persons in private households": PRIV,
                   "residents": scc.POP}


def frames(squares: list[list[tuple[dict, dict]]], columns: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cells and 1 km squares. Per cell: what is published, and what it really holds (the square sums this)."""
    cell_rows, square_rows = [], []
    for i, cells in enumerate(squares):
        total = dict.fromkeys(columns, 0.0)
        for published, true in cells:
            cell_rows.append({"kx": i, "ky": 0, **{c: published.get(c, 0.0) for c in columns}})
            for c in columns:
                total[c] += true.get(c, published.get(c, 0.0))
        square_rows.append({"kx": i, "ky": 0, **total})
    cells_frame, squares_frame = pd.DataFrame(cell_rows), pd.DataFrame(square_rows)
    for frame in (cells_frame, squares_frame):
        frame[columns] = frame[columns].astype(np.float32)
        frame["kx"], frame["ky"] = frame["kx"].astype(np.int32), frame["ky"].astype(np.int32)
        frame["tx"], frame["ty"] = frame["kx"] // 10, frame["ky"] // 10
    return cells_frame, squares_frame


def household_world(n_squares=400, seed=3, whole_households=False):
    """Squares with published cells, hidden cells and empty cells; the hidden cells hold HOUSEHOLDS etc."""
    rng = np.random.default_rng(seed)
    columns = [scc.POP, scc.HH, scc.AVERAGE_SIZE, scc.FAMILIES, "priv_true"]
    squares = []
    for _ in range(n_squares):
        cells = [({scc.POP: 40, scc.HH: 12, scc.AVERAGE_SIZE: 2.4, scc.FAMILIES: 9, "priv_true": 29},) * 2]
        for _ in range(rng.integers(7, 14)):
            kind = rng.random()
            if kind < 0.45:
                hh = int(rng.integers(3, 13))
                published = {scc.POP: round(hh * 2.5), scc.HH: hh, scc.AVERAGE_SIZE: 2.4, scc.FAMILIES: 0.75 * hh,
                             "priv_true": round(2.4 * hh)}
                cells.append((published, published))
            elif kind < 0.85:
                residents = int(rng.choice(list(HOUSEHOLDS)))
                mean = HOUSEHOLDS[residents]
                households = mean if not whole_households else int(mean) + float(rng.random() < mean - int(mean))
                cells.append(({scc.POP: residents},
                              {scc.POP: residents - TOO_HIGH[residents], scc.HH: households,
                               scc.FAMILIES: 0.75 * households, "priv_true": PERSONS[residents]}))
            else:
                cells.append(({}, {}))
        squares.append([(published, true) for published, true in cells])
    cells, squares = frames(squares, columns)
    squares[scc.AVERAGE_SIZE] = (squares["priv_true"] / squares[scc.HH]).astype(np.float32)
    return scc.add_private_persons(cells), scc.add_private_persons(squares)


def test_regression_finds_the_hidden_content_of_every_universe():
    cells, squares = household_world()
    totals = scc.measure_totals(cells, squares, SMALL_UNIVERSES)
    for residents, name in CLASS_OF.items():
        row = f"hidden {name}"
        found = totals["values"].loc[row]
        assert found["households"] == pytest.approx(HOUSEHOLDS[residents], abs=1e-3)
        assert found["families"] == pytest.approx(0.75 * HOUSEHOLDS[residents], abs=1e-3)
        assert found["persons in private households"] == pytest.approx(PERSONS[residents], abs=1e-3)
        assert found["residents"] == pytest.approx(-TOO_HIGH[residents], abs=1e-3)
    assert totals["values"].loc["hidden 13-15"].abs().max() < 1e-9  # no such cell: nothing to find
    assert totals["cells"]["hidden 3"] > 100


def test_regression_finds_whole_households_within_two_percent():
    cells, squares = household_world(n_squares=3000, seed=5, whole_households=True)
    found = scc.measure_totals(cells, squares, {"households": scc.HH})["values"]["households"]
    for residents, name in CLASS_OF.items():
        assert found[f"hidden {name}"] == pytest.approx(HOUSEHOLDS[residents], rel=0.02)


def test_regression_finds_what_a_published_number_stands_for():
    rng, behind = np.random.default_rng(6), {3: 2.7, 4: 4.1, 12: 12.0}
    squares = [[({scc.POP: 2 * n, scc.HH: n}, {scc.HH: behind[n]}) for n in rng.choice(list(behind), rng.integers(8, 14))]
               for _ in range(200)]
    found = scc.measure_totals(*frames(squares, [scc.POP, scc.HH]), {"households": scc.HH})["published"]
    assert found["true minus published"][["published 3", "published 4", "published 10-14"]].tolist() \
        == pytest.approx([-0.3, 0.1, 0], abs=1e-3)


def test_squares_outside_the_measured_range_do_not_count():
    cells, squares = household_world(n_squares=300)
    # a square with 20 residents, one with 4,000 and one with 8 households, each far off the truth
    for k, (residents, households) in enumerate([(20, 400.0), (4000, 400.0), (200, 8.0)]):
        cells_extra, squares_extra = frames(
            [[({scc.POP: 5, scc.AVERAGE_SIZE: 2.0}, {scc.POP: residents, scc.HH: households, scc.AVERAGE_SIZE: 2.0})]],
            [scc.POP, scc.HH, scc.AVERAGE_SIZE, scc.FAMILIES])
        cells_extra["kx"], squares_extra["kx"] = 10_000 + k, 10_000 + k
        cells = pd.concat([cells, scc.add_private_persons(cells_extra)], ignore_index=True)
        squares = pd.concat([squares, scc.add_private_persons(squares_extra)], ignore_index=True)
    found = scc.measure_totals(cells, squares, {"households": scc.HH})
    assert found["squares"] == 300
    assert found["values"].loc["hidden 3", "households"] == pytest.approx(1.2, abs=1e-3)


def test_weight_of_a_square_falls_with_its_cells():
    assert scc.square_weights(np.array([0, 10]), scc.SQUARE_VARIANCE).tolist() == pytest.approx([1 / 2, 1 / 18])
    assert scc.square_weights(np.array([0, 10]), scc.OWNER_VARIANCE).tolist() == pytest.approx([1 / 4, 1 / 34])


def test_weighted_fit_gives_the_exact_answer_when_the_squares_agree():
    rng = np.random.default_rng(0)
    design = rng.integers(0, 5, size=(50, 3)).astype(float)
    truth = np.array([[1.5], [-0.25], [0.0]])
    coef, se = scc.weighted_fit(design, design @ truth, design.sum(axis=1), scc.SQUARE_VARIANCE)
    assert coef == pytest.approx(truth, abs=1e-9)
    assert se.max() < 1e-9


# ------------------------------------------------------------------------------------------ sizes, profiles

def test_shifted_sizes_hit_households_and_persons():
    measured = np.array([0.268, 0.681, 0.257, 0.063, 0.017, 0.003])  # sum 1.289, as measured at 3 residents
    sizes, theta = scc.fit_sizes(measured, households=1.160, persons=2.778)
    assert sizes.sum() == pytest.approx(1.160, abs=1e-6)
    assert (sizes * scc.SIZE_PERSONS).sum() == pytest.approx(2.778, abs=1e-6)
    assert theta > 0  # the measured sizes were too small for the persons
    assert np.all(np.diff(np.log(sizes / measured)) > 0)  # the shift is exp(theta * persons), the same for every size


def test_six_and_more_count_6_4_persons():
    # 6.3 persons per household can only be reached because the last class counts more than 6
    sizes, _ = scc.fit_sizes(np.full(6, 0.2), households=2.0, persons=12.6)
    assert (sizes * scc.SIZE_PERSONS).sum() == pytest.approx(12.6, abs=1e-6)
    assert scc.SIZE_PERSONS[-1] == 6.4


def test_sizes_that_cannot_give_the_persons_stop_the_measurement():
    with pytest.raises(ValueError, match="no shift of the sizes"):
        scc.fit_sizes(np.full(6, 0.2), households=1.0, persons=7.0)


def profile_world():
    """Hidden cells of 3 to 6 residents hold [0.6, 0.4, 0.0] of the classes A, B, C, those of 7 to 15 hold
    [0.2, 0.8, -0.2], those of 16 to 20 hold 5 of each."""
    truth = {5: [0.6, 0.4, 0.0], 9: [0.2, 0.8, -0.2], 18: [5.0, 5.0, 5.0]}
    rng = np.random.default_rng(2)
    squares = []
    for _ in range(500):
        cells = [({scc.POP: 40, scc.HH: 12, "TOT": 12, "A": 6, "B": 6, "C": 0},) * 2]
        for _ in range(rng.integers(6, 12)):
            if rng.random() < 0.5:
                tot = int(rng.integers(3, 13))
                published = {scc.POP: tot * 2, scc.HH: tot, "TOT": tot, "A": tot - 1, "B": 1, "C": 0}
                cells.append((published, published))
            else:
                residents = int(rng.choice(list(truth)))
                a, b, c = truth[residents]
                cells.append(({scc.POP: residents}, {scc.POP: residents, "A": a, "B": b, "C": c}))
        squares.append(cells)
    return frames(squares, [scc.POP, scc.HH, "TOT", "A", "B", "C"])


def test_profile_pools_the_small_classes_clips_negative_parts_and_scales_to_100():
    cells, squares = profile_world()
    result = scc.measure_topic(cells, squares, scc.Topic("T", "TOT", ["A", "B", "C"]))
    assert result["coef"].loc["hidden 3-6"].tolist() == pytest.approx([0.6, 0.4, 0.0], abs=1e-4)
    assert result["coef"].loc["hidden 7-15"].tolist() == pytest.approx([0.2, 0.8, -0.2], abs=1e-4)
    assert result["coef"].loc["hidden 16-20"].tolist() == pytest.approx([5, 5, 5], abs=1e-4)
    n_small, n_mid = result["cells"]["hidden 3-6"], result["cells"]["hidden 7-15"]
    pooled = (np.array([0.6, 0.4, 0.0]) * n_small + np.array([0.2, 0.8, -0.2]) * n_mid) / (n_small + n_mid)
    assert result["unclipped_sum"] == pytest.approx(pooled.sum(), abs=1e-4)
    # the class with 16 to 20 residents is not in the profile
    assert result["negative_part"] == pytest.approx(pooled[2], abs=1e-4)
    expected = np.maximum(pooled, 0) / np.maximum(pooled, 0).sum() * 100
    assert result["profile"].tolist() == pytest.approx(expected.tolist(), abs=1e-3)
    assert result["profile"].sum() == pytest.approx(100)
    assert result["profile"]["C"] == 0


def test_couples_without_children_share_over_4_to_20_residents():
    truth = {3: (0.6, 0.3), 5: (0.4, 0.8), 8: (0.5, 1.0), 11: (0.5, 1.5), 15: (0.4, 1.4)}
    rng = np.random.default_rng(4)
    squares = []
    for _ in range(500):
        cells = [({scc.POP: 40, scc.HH: 12},) * 2]
        for _ in range(rng.integers(6, 12)):
            if rng.random() < 0.4:
                cells.append(({scc.POP: 20, scc.HH: 8}, {scc.POP: 20, scc.HH: 8}))
            else:
                residents = int(rng.choice(list(truth)))
                without, with_ = truth[residents]
                found = {scc.COUPLES_WITHOUT_CHILD: without, scc.COUPLES_WITH_CHILD: with_}
                cells.append(({scc.POP: residents}, found))
        squares.append(cells)
    cells, squares = frames(squares, [scc.POP, scc.HH, scc.COUPLES_WITHOUT_CHILD, scc.COUPLES_WITH_CHILD])
    result = scc.measure_couples(cells, squares)
    table = result["table"]
    assert table.loc["hidden 3", "share without children"] == pytest.approx(0.6 / 0.9, abs=1e-4)
    assert table.loc["hidden 5-6", "without children"] == pytest.approx(0.4, abs=1e-4)
    cells_per_class = result["cells"]
    kept = ["hidden 4", "hidden 5-6", "hidden 7-8", "hidden 9-12", "hidden 13-20"]
    pooled_classes = ((5, "5-6"), (8, "7-8"), (11, "9-12"), (15, "13-20"))
    without = sum(truth[r][0] * cells_per_class[f"hidden {c}"] for r, c in pooled_classes)
    total = sum(sum(truth[r]) * cells_per_class[f"hidden {c}"] for r, c in pooled_classes)
    assert result["share_4_to_20"] == pytest.approx(without / total, abs=1e-4)
    assert set(kept) <= set(table.index)


KINDS = list(DWELLINGS_PER_BUILDING)
DWELLING_CLASSES = [f"{kind}_Wohnung_Gebaeudetyp_Groesse" for kind in KINDS]
BUILDING_CLASSES = [f"{kind}_Geb_Gebaeudetyp_Groesse" for kind in KINDS]
DWELLING_PROFILE = [72.3, 2.7, 0.7, 11.5, 0.4, 0.1, 0.8, 0, 0, 11.5]  # dwellings by building type, percent
BUILDING_PROFILE = [78.3, 2.9, 0.8, 6.2, 0.2, 0.1, 0.2, 0, 0, 11.3]  # the profile of the buildings by type


def test_buildings_by_type_follow_from_the_dwellings_by_type():
    derived = scc.buildings_from_dwellings(pd.Series(DWELLING_PROFILE, index=DWELLING_CLASSES))
    assert derived.tolist() == pytest.approx(BUILDING_PROFILE, abs=0.05)
    assert derived.sum() == pytest.approx(100)


def test_buildings_by_type_need_the_dwellings_in_the_order_of_the_building_types():
    swapped = pd.Series(DWELLING_PROFILE, index=[DWELLING_CLASSES[1], DWELLING_CLASSES[0], *DWELLING_CLASSES[2:]])
    with pytest.raises(ValueError, match="not the dwellings by building type"):
        scc.buildings_from_dwellings(swapped)


# ------------------------------------------------------------------------------------------------- owners

EXPECTED = {(3, 3): 1.2, (4, 4): 1.4, (5, 5): 1.6, (6, 6): 1.8}


def owner_cell(kind, rng):
    """(households, residents, quote in percent, rented dwellings, dash, true owners) of one cell of the given kind."""
    n = int(rng.integers(3, 30))
    if kind == "dash lone":
        return n, 2 * n, 0.0, 0, True, 1.0 if n == 3 else 0.4 * min(n, 8)
    if kind == "dash some":
        return n, 2 * n, 0.0, int(rng.integers(1, n - 1)), True, 1.5
    if kind == "dash nearly":
        return n, 2 * n, 0.0, n, True, 0.0
    if kind == "dash big":
        return 40, 80, 0.0, 5, True, 0.0
    if kind == "full":
        constant = -0.2 if n <= 4 else -0.4 if n <= 6 else -0.8
        return n, 2 * n, 100.0, 0, False, n + constant
    if kind == "mix lone":
        return n, 2 * n, 50.0, 0, False, 0.5 * n + 0.97
    if kind == "mix rented":
        return n, 2 * n, 40.0, 3, False, 0.4 * n
    if kind == "not listed":
        return n, 2 * n, 0.0, 0, False, 0.5 * n
    if kind == "hidden":
        residents = int(rng.integers(3, 7))
        return 0, residents, 0.0, 0, False, 0.84 * EXPECTED[(residents, residents)]
    return 0, 0, 0.0, 0, False, 0.0  # neither


OWNER_KINDS = ["dash lone", "dash some", "dash nearly", "dash big", "full", "mix lone", "mix rented", "not listed",
               "hidden", "neither"]


def owner_world(n_squares=600, seed=1):
    rng = np.random.default_rng(seed)
    rows, own = [], []
    for square in range(n_squares):
        truth = 0.0
        for kind in rng.choice(OWNER_KINDS, size=int(rng.integers(8, 16))):
            n, residents, quote, rented, dash, owners = owner_cell(kind, rng)
            rows.append({scc.HH: n, scc.POP: residents, scc.QUOTE: quote, scc.RENTED: rented, "dash": dash,
                         "row": square})
            truth += owners
        own.append(truth)
    return pd.DataFrame(rows), pd.DataFrame({"own": own})


def test_owner_constants_are_found_per_kind_of_cell():
    cells, squares = owner_world()
    # the published owners of the cells are quote x households; the square holds the true owners
    result = scc.fit_owner_constants(cells, squares, EXPECTED)
    found = {item["name"]: item for item in result["constants"]}
    truth = {
        "dash, none rented, 3 households": 1.0, "dash, none rented, 4+: share of min(n, 8)": 0.4,
        "dash, some rented": 1.5, "dash, nearly all rented": 0.0, "dash 30+": 0.0,
        "100% 3-4": -0.2, "100% 5-6": -0.4, "100% 7-29": -0.8, "mix, no rented dwelling": 0.97,
        "mix rented 3-4": 0.0, "mix rented 15-29": 0.0, "not listed: share of n": 0.5,
        "hidden: share of the expected households": 0.84, "neither": 0.0,
    }
    for name, value in truth.items():
        assert found[name]["value"] == pytest.approx(value, abs=1e-6), name
    assert found["dash, some rented"]["rule"] == rule.DASH_SOME_RENTED
    assert found["neither"]["rule"] is None
    assert {n for n, v in found.items() if v["rule"] is not None} == set(scc.owner_rule())
    assert result["squares"] == 600


def test_rule_column_is_the_constants_of_the_rule_module(monkeypatch):
    for name, value in (("DASH_THREE", 1.1), ("DASH_SHARE", 0.45), ("DASH_SOME_RENTED", 1.7),
                        ("NO_COUNT_SHARE", 0.9), ("NOT_LISTED_SHARE", 0.55), ("QUOTE_MORE", 1.2),
                        ("HIDDEN_RENTERS", ((5.0, 0.3), (7.0, 0.5), (30.0, 0.9)))):
        monkeypatch.setattr(rule, name, value)  # a second copy of a constant in the tool would not follow
    cells, squares = owner_world(n_squares=100)
    found = {item["name"]: item["rule"] for item in scc.fit_owner_constants(cells, squares, EXPECTED)["constants"]}
    assert found == {
        "dash, none rented, 3 households": 1.1, "dash, none rented, 4+: share of min(n, 8)": 0.45,
        "dash, some rented": 1.7,
        "dash, nearly all rented": 0.0, "dash 30+": 0.0,
        "100% 3-4": -0.3, "100% 5-6": -0.5, "100% 7-29": -0.9, "mix, no rented dwelling": 1.2,
        **{f"mix rented {name}": 0.0 for name in ("3-4", "5-6", "7-9", "10-14", "15-29", "30+")},
        "not listed: share of n": 0.55, "hidden: share of the expected households": 0.9, "neither": None}


def test_groups_follow_the_limit_of_few_households_of_the_rule(monkeypatch):
    monkeypatch.setattr(rule, "FEW", 25.0)
    cells, squares = owner_world(n_squares=50)
    names = [item["name"] for item in scc.fit_owner_constants(cells, squares, EXPECTED)["constants"]]
    assert "dash 25+" in names and "mix rented 25+" in names and "mix rented 15-24" in names
    groups = scc.owner_groups(cells, EXPECTED)
    dash = cells["dash"].to_numpy()
    assert (groups["dash 25+"] != 0).sum() == (dash & (cells[scc.HH].to_numpy() >= 25)).sum()


def square_row(kx, residents, households, ty=0):
    return {"kx": kx, "ky": 0, "tx": 0, "ty": ty, scc.POP: residents, scc.HH: households, scc.QUOTE: 50.0}


def test_owner_squares_are_the_listed_ones_without_homes_and_with_a_surrounding_square():
    squares = pd.DataFrame([
        square_row(0, 200, 90), square_row(1, 200, 90), square_row(2, 200, 90), square_row(3, 20, 90),
        square_row(4, 3500, 90), square_row(5, 200, 90, ty=7)])
    ten_km = pd.DataFrame([{"tx": 0, "ty": 0, scc.HH: 5000.0, scc.QUOTE: 40.0},
                           {"tx": 0, "ty": 7, scc.HH: 150.0, scc.QUOTE: 40.0}])  # square 5: under 200 households around
    cells = pd.DataFrame([{"kx": k, "ky": 0, scc.HH: 10.0, scc.DWELLINGS_A: 10.0} for k in range(6)])
    cells.loc[1, scc.DWELLINGS_A] = 0.0  # square 1 holds a home: 10 households beyond its dwellings
    dash = np.zeros(6, dtype=bool)
    listed = np.array([True, True, False, True, True, True])  # square 2 is not in the raw quote table
    linked, kept = scc.prepare_owner_data(cells, squares, ten_km, dash, listed)
    assert kept["kx"].tolist() == [0]
    assert linked["kx"].tolist() == [0] and linked["row"].tolist() == [0]
    assert kept.loc[0, "own"] == pytest.approx(45.0)  # 50 % of 90 households
    assert kept.loc[0, "surroundings"] == pytest.approx((2000 - 45) / (5000 - 90))


# ----------------------------------------------------------------------------- the files and the whole run


def write_level(folder: Path, level: str, frame: pd.DataFrame) -> None:
    """A merged table: centre of the cell plus one column per base name."""
    columns = {f"x_mp_{level}": frame["x"].to_numpy(), f"y_mp_{level}": frame["y"].to_numpy()}
    for name in frame.columns:
        if name not in ("x", "y", "kx", "ky", "tx", "ty"):
            columns[f"{name}_{level}-Gitter"] = frame[name].to_numpy(np.float64)
    pq.write_table(pa.table(columns), folder / f"01_merge_{level}.parquet")


def write_run(tmp_path: Path, drop: str | None = None):
    """Merged tables and raw quote tables of a small country; returns the topics to measure."""
    cells, squares = household_world(n_squares=200)
    zero = [scc.DWELLINGS_B, scc.BUILDINGS, scc.COUPLES_WITHOUT_CHILD, scc.COUPLES_WITH_CHILD, scc.OTHER_BUILDINGS,
            scc.OTHER_DWELLINGS, scc.ALL_BUILDINGS, scc.RENTED, "S1", "S2", "S3", "S4", "S5", "S6", "R1", "R2", "RTOT",
            "WTOT", *DWELLING_CLASSES, *BUILDING_CLASSES]
    for frame in (cells, squares):
        frame[scc.DWELLINGS_A] = frame[scc.HH]
        for name in dict.fromkeys(zero):
            frame[name] = np.float32(0)
        frame.drop(columns=["priv_true", PRIV], inplace=True)
    hidden = (cells[scc.HH] == 0) & (cells[scc.POP] > 0)  # the classes of "Raeume" hold 0.6 and 0.4 per hidden cell
    squares["R1"] = (0.6 * hidden.groupby(cells["kx"]).sum().reindex(squares["kx"]).to_numpy()).astype(np.float32)
    squares["R2"] = (0.4 * hidden.groupby(cells["kx"]).sum().reindex(squares["kx"]).to_numpy()).astype(np.float32)
    for name, percent in zip(DWELLING_CLASSES, DWELLING_PROFILE):  # the dwellings of a hidden cell by building type
        squares[name] = (percent / 100 * hidden.groupby(cells["kx"]).sum().reindex(squares["kx"]).to_numpy()
                         ).astype(np.float32)
    cells[scc.QUOTE] = np.where(cells[scc.HH] > 0, 50.0, 0.0).astype(np.float32)
    squares[scc.QUOTE] = 50.0
    position = cells.groupby("kx").cumcount().to_numpy()
    cells["x"] = cells["kx"] * 1000 + 50 + 100 * (position % 10)
    cells["y"] = cells["ky"] * 1000 + 50 + 100 * (position // 10)
    squares["x"], squares["y"] = squares["kx"] * 1000 + 500, squares["ky"] * 1000 + 500
    ten_km = pd.DataFrame({"x": np.arange(0, 20) * 10000 + 5000, "y": 5000,
                           scc.HH: 100000.0, scc.QUOTE: 50.0})
    if drop:
        cells = cells.drop(columns=drop)
    merged = tmp_path / "merged"
    merged.mkdir()
    write_level(merged, "100m", cells)
    write_level(merged, "1km", squares)
    write_level(merged, "10km", ten_km)
    quotes = tmp_path / "quotes"
    for level, frame in (("100m", cells), ("1km", squares)):
        (quotes / level).mkdir(parents=True)
        listed = frame[(frame[scc.QUOTE] > 0) | (frame.index % 5 == 0)]
        value = np.where(listed[scc.QUOTE] > 0, listed[scc.QUOTE], np.nan)  # a dash is a row without a number
        pq.write_table(pa.table({"x": listed["x"].to_numpy(), "y": listed["y"].to_numpy(), "value": value}),
                       quotes / level / "owner_occupier_0.parquet")
    return merged, quotes, [scc.Topic(scc.SIZE_TOPIC, scc.HH, ["S1", "S2", "S3", "S4", "S5", "S6"]),
                            scc.Topic("Raeume", "RTOT", ["R1", "R2"]),
                            scc.Topic(scc.DWELLINGS_TOPIC, "WTOT", DWELLING_CLASSES),
                            scc.Topic(scc.BUILDINGS_TOPIC, scc.ALL_BUILDINGS, BUILDING_CLASSES)]


def test_whole_run_on_small_files_finds_the_truth_and_writes_json(tmp_path, capsys, monkeypatch):
    merged, quotes, topics = write_run(tmp_path)
    monkeypatch.setattr(scc, "catalog_topics", lambda: topics)
    started = time.time()
    assert scc.main(["--merged", str(merged), "--quotes", str(quotes), "--out", str(tmp_path / "out" / "c.json")]) == 0
    assert time.time() - started < 10
    report = capsys.readouterr().out
    assert "Content of a hidden cell by published residents" in report
    assert "Households of a cell that shows a number" in report
    assert "dash, some rented" in report and "rule +1.50" in report
    data = json.loads((tmp_path / "out" / "c.json").read_text(encoding="utf-8"))
    assert data["totals"]["values"]["hidden 3"]["households"] == pytest.approx(1.2, abs=1e-3)
    assert data["totals"]["values"]["hidden 9-10"]["residents"] == pytest.approx(-1.1, abs=1e-3)
    assert data["sizes"]["3"]["households"] == pytest.approx(1.2, abs=1e-3)
    assert sum(data["sizes"]["3"]["shifted"]) == pytest.approx(1.2, abs=1e-6)
    persons = sum(s * p for s, p in zip(data["sizes"]["3"]["shifted"], scc.SIZE_PERSONS))
    assert persons == pytest.approx(3.0, abs=1e-6)
    assert list(data["buildings_from_dwellings"]) == BUILDING_CLASSES
    assert list(data["buildings_from_dwellings"].values()) == pytest.approx(BUILDING_PROFILE, abs=0.05)
    assert "derived from Whg_Gebaeudetyp" in report
    assert data["topics"]["Raeume"]["profile"] == {"R1": pytest.approx(60, abs=1e-3), "R2": pytest.approx(40, abs=1e-3)}
    assert data["owners"]["squares"] > 0


def test_a_missing_column_stops_the_run_with_file_and_column(tmp_path):
    merged, quotes, topics = write_run(tmp_path, drop=scc.FAMILIES)
    with pytest.raises(ValueError) as error:
        scc.run(merged, quotes, topics)
    assert "01_merge_100m.parquet" in str(error.value)
    assert f"{scc.FAMILIES}_100m-Gitter" in str(error.value)


def test_a_missing_quote_table_stops_the_run_with_the_path(tmp_path):
    merged, quotes, topics = write_run(tmp_path)
    (quotes / "100m" / "owner_occupier_0.parquet").unlink()
    with pytest.raises(FileNotFoundError, match="owner_occupier_0.parquet"):
        scc.run(merged, quotes, topics)
