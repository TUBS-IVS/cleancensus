"""Definitions of the release evidence on invented squares, checked by plain loops and by a known answer."""
import json

import numpy as np
import pandas as pd
import pytest

from cleancensus import households as h
from cleancensus.ab90_grid import OUTSIDE, RAW_POP, RULE_2022
from cleancensus.plausibility import HH_RAW
from cleancensus.stages import write_frame
from tests.test_ab90_inputs import write_archive
from tools import release_evidence as tool

SQUARES, CELLS = 80, 6
FULL = RULE_2022.strength


def invented():
    """Squares in two states. The mean age follows the household sizes of the release and a level of the square."""
    rng = np.random.default_rng(7)
    n = SQUARES * CELLS
    square = np.repeat(np.arange(SQUARES), CELLS)
    release = rng.integers(0, 6, (n, 6)).astype(float)
    release[:, 0] += 1
    base = release[rng.permutation(n)] * .75 + release * .25
    base *= (release.sum(axis=1) / base.sum(axis=1))[:, None]
    shares = release / release.sum(axis=1, keepdims=True)
    age = 60 - shares @ np.array([0, 2, 9, 14, 17, 20]) + rng.normal(0, 3, SQUARES)[square]
    people = np.round(release @ np.arange(1, 7) + rng.integers(-12, 6, n)).clip(4)
    cells = pd.DataFrame({
        h._CELL: [f"CRS3035RES100mN{2_700_000 + 10_000 * (q // 40) + 1000 * (q % 40 // 10) + 100 * (k // 3)}E{4_100_000 + 1000 * (q % 10) + 100 * (k % 3)}" for q, k in zip(square, np.tile(np.arange(CELLS), SQUARES))],
        h._GROUP: [f"square {q}" for q in square], "Land": np.where(square < 40, "02", "09"), RAW_POP: people, HH_RAW: release.sum(axis=1),
        h._POP: people, h.HH_ADJ_100: release.sum(axis=1), OUTSIDE: 0., tool.AVG_AGE: age})
    cells.loc[3, [RAW_POP, HH_RAW]] = np.nan                         # nothing published
    cells.loc[10, OUTSIDE] = 2.                                      # a home
    cells.loc[n - 1, h._GROUP] = None                                # no square
    cells.loc[17, h._CELL] = "CRS3035RES100mN3200000E4350000"        # in the region that is left out
    age[25] = np.nan                                                 # residents without ages in both files
    published = np.where(release >= 3, release, np.nan)

    def grid(sizes, shift, seniors):
        households = np.zeros((n, h._COUNT))
        households[:, :6], households[:, 18:] = sizes, sizes.sum(axis=1)[:, None] * [.2, .2, .6]  # seniors only, mixed, without seniors
        return tool.Grid(households, people * (1 - seniors), people * seniors, age + shift * rng.normal(0, 1, n) + 5)

    return cells, {"base": grid(base, 2., .1), "release": grid(release, 1., .15)}, published


@pytest.fixture(scope="module")
def data():
    cells, grids, published = invented()
    return cells, grids, published, *tool.evidence(cells, grids, published, FULL)


def test_shortfalls_follow_their_definition(data):
    cells, grids, published, result, squares = data
    need = lambda row: sum((k + 1) * v for k, v in enumerate(row) if v == v)
    counts, left, whole = {"published": 0, "base": 0, "release": 0}, [], {}
    published_sums = {True: [0, 0], False: [0, 0]}                   # residents and households, by whether the cell stays short
    for i, cell in cells.iterrows():
        if not (cell[RAW_POP] > 0 and cell[HH_RAW] > 0):
            continue
        gap = {"published": need(published[i]) - cell[RAW_POP], **{name: need(g.sizes[i]) - max(0, cell[h._POP] - cell[OUTSIDE]) for name, g in grids.items()}}
        for name in counts:
            counts[name] += gap[name] > 5
        if cell[h._GROUP] is not None:
            whole[cell[h._GROUP]] = whole.get(cell[h._GROUP], 0) + gap["release"]
        published_sums[gap["release"] > 5][0] += cell[RAW_POP]
        published_sums[gap["release"] > 5][1] += cell[HH_RAW]
        if gap["release"] > 5:
            left.append(cell[h._GROUP])
    assert {name: result["shortfall"][name][-1] for name in counts} == counts and counts["release"] > 10
    assert result["shortfall"]["limits"][-1] == 5
    assert result["left"]["cells"] == len(left) == squares.short_harmonized.sum()
    assert 0 < result["left"]["square_is_short"] == sum(whole.get(q, -1) > 0 for q in left) < len(left)
    short, other = (residents / households for residents, households in (published_sums[True], published_sums[False]))
    assert result["left"]["residents_per_household"] == pytest.approx([short, other], abs=.001) and short < other
    assert result["comparable_cells"] == len(cells) - 1 == squares.comparable_cells.sum()
    assert squares.short_published.sum() == counts["published"]
    assert sorted(squares.state.unique()) == [2, 9]


def test_the_explained_share_finds_the_sizes_that_made_the_ages(data):
    _, _, _, result, _ = data
    base, release = (result["explained"]["files"][name] for name in ("base", "release"))
    assert release["share"] > .999 > .9 > base["share"]
    low, high = release["against_base"]
    assert 0 < low < release["share"] - base["share"] < high and base["against_base"] == [0, 0]
    # Without the unpublished cell, the home, the cell without a square and the one in the region left out.
    assert result["explained"]["cells"] == SQUARES * CELLS - 4
    curve = {length: (share, rest) for length, share, rest in result["strength"]["curve"]}
    assert curve[0] == (base["share"], 1.) and curve[FULL][0] == release["share"]
    assert curve[FULL][1] == release["missing_beyond_noise"]
    by_state = {number: shares for number, *shares in result["strength"]["explained_by_state"]}
    assert list(by_state) == [2, 9] and by_state[9][sorted(curve).index(FULL)] == result["states"][1][8]
    assert 0 < release["mean_age_error"] < base["mean_age_error"]


def plain_regression(cells, sizes):
    """Squared errors and totals of the used cells the long way: one square after another, least squares without the own fold."""
    used = [i for i in range(len(cells)) if i not in (3, 10, 17, len(cells) - 1)]
    squares = list(dict.fromkeys(cells[h._GROUP][i] for i in used))
    folds = np.random.default_rng(tool.SEED).integers(0, tool.FOLDS, len(squares))
    x, y, root, fold, square = [], [], [], [], []
    for k, name in enumerate(squares):
        own = [i for i in used if cells[h._GROUP][i] == name]
        weight, age = (cells[column].to_numpy(dtype=float)[own] for column in (RAW_POP, tool.AVG_AGE))
        shares = sizes[own, 1:] / sizes[own].sum(axis=1)[:, None]
        x += list(shares - weight @ shares / weight.sum())
        y += list(age - weight @ age / weight.sum())
        root += list(np.sqrt(weight))
        fold += [folds[k]] * len(own)
        square += [k] * len(own)
    x, y, root, fold = np.array(x), np.array(y), np.array(root), np.array(fold)
    left = np.empty(len(y))
    for f in range(tool.FOLDS):
        rest = fold != f
        slopes = np.linalg.lstsq(x[rest] * root[rest, None], y[rest] * root[rest], rcond=None)[0]
        left[~rest] = y[~rest] - x[~rest] @ slopes
    return (root * left) ** 2, (root * y) ** 2, np.array(square)


def test_the_explained_share_leaves_out_the_own_fold(data):
    cells, grids, _, result, _ = data
    before, total, square = plain_regression(cells, grids["base"].sizes)
    after, _, _ = plain_regression(cells, grids["release"].sizes)
    base, release = (result["explained"]["files"][name] for name in ("base", "release"))
    assert [base["share"], release["share"]] == pytest.approx([1 - e.sum() / total.sum() for e in (before, after)], abs=1e-4)
    # The interval of the gain: a ratio of two sums over squares, with 1.96 standard errors.
    gain = (before - after).sum() / total.sum()
    residual = [(before - after)[square == k].sum() - gain * total[square == k].sum() for k in range(square.max() + 1)]
    margin = 1.96 * sum(v * v for v in residual) ** .5 / total.sum()
    assert release["against_base"] == pytest.approx([gain - margin, gain + margin], abs=1e-4)


def test_the_missing_persons_by_age_follow_their_definition(data):
    _, grids, _, result, _ = data

    def missing(grid, ages):
        """From 65 on and under 65: the smallest households have only persons of this age, each mixed one has at least one."""
        sums = [0., 0.]
        for k, (only, there) in enumerate(((18, ages.old), (20, ages.young))):
            for households, persons in zip(grid.households, there):
                left, need = households[only], households[19]
                for size in range(6):
                    taken = min(left, households[size])
                    left, need = left - taken, need + (size + 1) * taken
                sums[k] += max(0., need - persons)
        return sums

    base, release = grids["base"], grids["release"]
    expected = {"base": missing(base, base), "release": missing(release, release), "base_with_the_ages_of_the_release": missing(base, release)}
    assert result["missing_by_age"].pop("order") == ["65 and over", "under 65"]
    assert {name: pytest.approx(values, abs=.51) for name, values in expected.items()} == result["missing_by_age"]
    assert len({round(v) for values in expected.values() for v in values}) == 6  # so that no two of them can be confused


def test_sizes_and_ages_follow_their_definition(data):
    cells, grids, published, result, _ = data
    rows = cells[HH_RAW].fillna(0).to_numpy() > 0
    stated = np.nan_to_num(published)[rows]
    fitted = grids["release"].sizes[rows]
    assert result["sizes"]["numbers"] == [*(stated > 0).sum(axis=0), (stated > 0).sum()] and result["sizes"]["dashes"] == [*(stated == 0).sum(axis=0), (stated == 0).sum()]
    assert result["sizes"]["distance_to_numbers"]["release"] == [0] * 7  # the invented census publishes the release from 3 on
    in_dashes = [fitted[stated[:, k] == 0, k].sum() for k in range(6)]
    np.testing.assert_allclose(result["sizes"]["households_in_dashes"]["release"], [*in_dashes, sum(in_dashes)], atol=.5)
    pairs = [(e, s) for estimate, row in zip(grids["base"].sizes[rows], stated) for e, s in zip(estimate, row) if s]
    assert result["sizes"]["at_most_one"] == {"base": sum(e <= 1 for e, _ in pairs), "release": 0}
    assert result["sizes"]["below_half"] == {"base": sum(e < s / 2 for e, s in pairs), "release": 0}
    assert result["sizes"]["mean_shift_by_noise"] == pytest.approx(1.08, abs=.005)
    name, number, before, after = result["mean_age"]["groups"][0]
    assert (name, number) == ("All cells", SQUARES * CELLS - 3) and after < before  # the common shift of 5 years is taken off
    used = np.setdiff1d(np.arange(len(cells)), [3, 10, 25])
    weight = cells[RAW_POP].to_numpy()[used]
    old, new = ((grids[name].mean_age - cells[tool.AVG_AGE])[used] for name in ("base", "release"))
    old, new = (np.abs(error - np.average(error, weights=weight)) for error in (old, new))
    assert [before, after] == pytest.approx([np.average(old, weights=weight), np.average(new, weights=weight)], abs=1e-4)
    assert result["mean_age"]["residents_closer"] == pytest.approx(sum(w for w, a, b in zip(weight, old, new) if b < a) / weight.sum(), abs=.001)
    assert [row[:3] for row in result["states"]] == [[2, "Hamburg", 239], [9, "Bavaria", 240]]


def test_the_command_reads_files_and_refuses_another_order(tmp_path):
    cells, grids, published = invented()
    write_archive(tmp_path, *(";".join([c, f"{int(t)}", *("–" if v != v else f"{int(v)}" for v in row)]) for c, t, row in zip(cells[h._CELL], cells[HH_RAW].fillna(0), published) if t))
    for name, grid in grids.items():
        ages = np.zeros((len(cells), 101))
        ages[:, 40], ages[:, 70] = grid.young, grid.old
        frame = pd.concat([cells, pd.DataFrame(grid.households, columns=h._CATEGORIES), pd.DataFrame(ages, columns=h._AGES)], axis=1)
        write_frame(frame, tmp_path / f"{name}.parquet", {"household_strength": .4} if name == "release" else {})
    write_frame(frame.iloc[::-1], tmp_path / "turned.parquet", {})

    def run(base, release, *other):
        tool.main(["--base", str(tmp_path / base), "--release", str(tmp_path / release), "--raw", str(tmp_path), "--out", str(tmp_path / "out"), *other])
        return json.loads((tmp_path / "out/evidence.json").read_text(encoding="utf-8"))

    result = run("base.parquet", "release.parquet", "--other", f"same={tmp_path / 'base.parquet'}")
    direct, squares = tool.evidence(cells, {n: tool.read(tmp_path / f"{n}.parquet") for n in ("base", "release")}, published, .4)
    assert result["shortfall"]["release"] == direct["shortfall"]["release"] and result["shortfall"]["same"] == result["shortfall"]["base"]
    # The file stores how far its household step goes. This length belongs to the values of the file.
    assert result["strength"]["curve"] == direct["strength"]["curve"] and result["strength"]["release"] == .4
    assert next(share for length, share, _ in result["strength"]["curve"] if length == .4) == result["explained"]["files"]["release"]["share"]
    assert result["files"]["base"]["bytes"] == (tmp_path / "base.parquet").stat().st_size and len(result["files"]["same"]["sha256"]) == 64
    pd.testing.assert_frame_equal(pd.read_csv(tmp_path / "out/contradictions.csv"), squares, check_dtype=False)
    assert "Length of the household step" in (tmp_path / "out/evidence.txt").read_text(encoding="utf-8")
    assert run("release.parquet", "base.parquet")["strength"]["release"] == 1  # a file without the entry went the full way
    with pytest.raises(ValueError, match="another order"):
        run("base.parquet", "release.parquet", "--other", f"turned={tmp_path / 'turned.parquet'}")
