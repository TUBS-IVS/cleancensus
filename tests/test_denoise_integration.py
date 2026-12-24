"""The IPF steps ages_100m, topics8_100m and extend_100m with denoised cell values.

``small_pipeline`` sends a small synthetic census through the real stage functions.
Only the 10 km steps are left out: the 1 km tables are built directly, with
categories that add up to their totals.
"""
import shutil
from concurrent import futures
from functools import cache
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from cleancensus import ages_stage, names, stages, topics8
from cleancensus.config import PRODUCER_STAGES, DenoiseConfig, load_config
from cleancensus.denoise import LinearModel
from cleancensus.denoise_stage import apply_denoised, run_denoise
from cleancensus.harmonization import BLEND_OWN, BLEND_STD, TrustBlend, build_topic_specs_for_level
from cleancensus.hierarchy import HIERARCHICAL_TOPICS
from cleancensus.stages import read_fit
from cleancensus.tenure import (COUNT_COLS, DWG_100, DWG_ADJ_100, OWN_1, OWN_100, QUOTE_1, QUOTE_100, RENT_1,
                                RENT_100, RENTED_1, RENTED_100, run_tenure)
from cleancensus.topics import build_new_topic_specs
from cleancensus.vacancy import (DWG_1, DWG_ADJ_1, HH_1, OCC_1, OCC_100, QUOTE_1 as VACANCY_1,
                                 QUOTE_100 as VACANCY_100, VAC_1, VAC_100, run_vacancy)
from tests._bitwise import assert_bitwise_equal
from tests._synthetic_census import (FIVE_CLASS_COLUMNS, FINE_AGE_COLUMNS_1KM, SIZE_COLUMNS, TEN_YEAR_COLUMNS,
                                     make_census)

ON = DenoiseConfig(enabled=True)
LEARN_FROM_ALL = DenoiseConfig(enabled=True, learn_share=1.0)
POPULATION = "Einwohner_Bevoelkerungszahl_100m-Gitter"
HH_TOTAL = "Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_100m-Gitter"
HH_TOTAL_ADJ = f"{HH_TOTAL}_adj"
AGE_COLS = ages_stage.age_cols()
AGE_TABLE_COLUMNS = TEN_YEAR_COLUMNS + FIVE_CLASS_COLUMNS
SIZE_COLUMNS_1KM = [c.replace("_100m-", "_1km-") for c in SIZE_COLUMNS]
NEW_TOPICS = ["HH_Seniorenstatus", "HH_Familientyp", "Whg_Gebaeudetyp"]
SPECS = build_topic_specs_for_level("100m") + build_new_topic_specs("100m", names=NEW_TOPICS)
HOUSEHOLD_TOTALS = [s.child_row_total_col for s in SPECS
                    if s.child_row_total_col.startswith("Insgesamt_Haushalte_")]


def assert_close(actual, desired, rel=0.0, abs=0.0):
    if isinstance(actual, pd.DataFrame):
        pd.testing.assert_index_equal(actual.index, desired.index)
    np.testing.assert_allclose(np.asarray(actual, float), np.asarray(desired, float), rtol=rel, atol=abs)


class SmallPipeline:
    """``small_pipeline(denoise)`` gives the last 100 m table and the 1 km table.

    ``merged`` holds the merged cells as all tables from the ages stage on carry
    them: 0 where nothing is published.  ``denoise=None`` runs a configuration
    that has no such attribute.  With the 20 squares of ``small_pipeline`` no
    regression is learned and the estimate is the local profile; ``learned_pipeline``
    has enough cells for some size classes.

    ``small_cells`` switches on the rules for hidden cells and shared household groups. As in the
    published tables, all household tables then have the same totals.
    """

    def __init__(self, directory, n_squares=20, small_cells=False):
        self._directory, self._runs, self._small_cells = directory, 0, small_cells
        self.tables = cache(self.run)
        _, self._cells, self._parents = make_census(5, n_squares=n_squares)
        self._add_topics()
        self.merged = self._cells.fillna(0)

    def _add_topics(self):
        """Complete the columns of all topics and build the 1 km table."""
        cells, rng = self._cells, np.random.default_rng(1)
        square, extra = cells["GITTER_ID_1km"], {}
        km = self._parents.set_index("GITTER_ID_1km").sort_index()
        population = km["Einwohner_Bevoelkerungszahl_1km-Gitter"]
        ages = km[[c.replace("_100m-", "_1km-") for c in TEN_YEAR_COLUMNS]].fillna(0).to_numpy() + 1
        ages = ages[:, np.minimum(np.arange(101) // 10, 8)]
        table = {"POP_TOTAL_1km_adj": population, "has_no_children": False, **km[FINE_AGE_COLUMNS_1KM].fillna(0)}
        table |= dict(zip(AGE_COLS, (ages / ages.sum(axis=1, keepdims=True) * population.to_numpy()[:, None]).T))

        for spec in SPECS:
            for c in spec.child_cat_cols:
                if c not in cells:
                    extra[c] = pd.Series(rng.integers(2, 9, len(cells))).where(lambda v: v > 2).astype(float)
            total = spec.child_row_total_col
            if total.startswith("Insgesamt_Bevoelkerung_"):
                extra[total] = cells[POPULATION]
            elif total in HOUSEHOLD_TOTALS and total != HH_TOTAL and self._small_cells:
                extra[total] = cells[HH_TOTAL]
            elif total in HOUSEHOLD_TOTALS and total != HH_TOTAL:
                # Each table has its own noise and its own unpublished cells.
                extra[total] = ((cells[HH_TOTAL] + rng.integers(-3, 4, len(cells))).clip(lower=3)
                                .where(rng.random(len(cells)) > 0.05))
            elif total != HH_TOTAL:
                parts = [extra.get(c, cells.get(c)) for c in spec.child_cat_cols]
                extra[total] = pd.concat(parts, axis=1).sum(axis=1)

            source = HH_TOTAL if total in HOUSEHOLD_TOTALS else total
            total_1km = extra.get(source, cells.get(source)).groupby(square).sum() * 1.02
            counts = 1 + np.column_stack([extra.get(c, cells.get(c)).groupby(square).sum()
                                          for c in spec.child_cat_cols])
            table[total.replace("_100m-", "_1km-") + "_adj"] = total_1km
            # As the 1 km stage leaves them: the foreign groups add up to the foreign count.
            parts, amount = [], total_1km.to_numpy()
            for part in np.split(counts, [2], axis=1) if spec.name in HIERARCHICAL_TOPICS else [counts]:
                parts.append(part / part.sum(axis=1, keepdims=True) * amount[:, None])
                amount = parts[0][:, 1]
            table |= dict(zip(spec.parent_cat_cols, np.hstack(parts).T))
        region = {"Land": 3, "Regierungsbezirk": 1, "Kreis": (pd.factorize(square)[0] >= 10) + 1}
        self._cells = pd.concat([cells, pd.DataFrame(extra | region, index=cells.index)], axis=1)
        self.parents = pd.DataFrame(table, index=km.index)

    def __call__(self, denoise, *, blank_cell=None):
        tables = self.tables(denoise, blank_cell=blank_cell)
        return tables["extend"], self.parents

    def run(self, denoise, *, blank_cell=None, orphans=False, shuffle=False, integers=False,
            subset=False, extra_column=None):
        """Output tables of the three stages by name.

        ``orphans``: the first km square is missing in the 1 km tables.
        ``shuffle``: the stages get the cells in another order than ``denoise``.
        ``integers``: the replaced columns are integers.
        """
        self._runs += 1
        work, outputs = self._directory / f"{self._runs}/work", self._directory / f"{self._runs}/outputs"
        work.mkdir(parents=True)
        cfg = SimpleNamespace(
            work_dir=work, outputs_dir=outputs, out_1=outputs / "1km.parquet", out_100=outputs / "100m.parquet",
            resolved_path_100=work / names.work("gender" if subset else "topics8", "100m"),
            topics=NEW_TOPICS, mode="subset" if subset else "national", ars_prefixes=["03101"] if subset else [],
            two_level_topics=True, full_weight_dwelling_types=True, building_types_from_dwellings=True,
            fill_hidden_cells=self._small_cells, residents_outside_households=False,
            shared_household_groups=self._small_cells,
            fine_age_groups=True, stages={"ages": True})
        if denoise is not None:
            cfg.denoise = denoise

        def write(frame, stage, level):
            frame.to_parquet(work / names.work(stage, level), index=False)

        cells, squares, parents = self._cells.copy(), self._parents, self.parents.reset_index()
        if blank_cell is not None:
            cells.loc[blank_cell, AGE_TABLE_COLUMNS] = np.nan
        if orphans:
            gone = cells["GITTER_ID_1km"].iloc[0]
            squares, parents = (t[t["GITTER_ID_1km"] != gone] for t in (squares, parents))
        write(cells, "merge", "100m")
        write(squares, "merge", "1km")
        if denoise is not None and denoise.enabled:
            run_denoise(cfg)

        totals = cells.assign(POP_TOTAL_100m=cells[POPULATION])
        if integers:
            changed = AGE_TABLE_COLUMNS + SIZE_COLUMNS + HOUSEHOLD_TOTALS
            totals[changed] = totals[changed].fillna(0).astype(np.int64)
        if shuffle:
            totals = totals.sample(frac=1, random_state=3)
        if extra_column is not None:
            totals[extra_column] = 1.0
        write(totals, "totals", "100m")
        write(parents, "ages", "1km")
        ages_stage.run_ages_100m(cfg)

        shutil.copy(work / names.work("ages", "100m"), work / names.work("gender", "100m"))
        write(parents, "topics8", "1km")
        topics8.run_topics8_100m_stage(cfg)
        outputs.mkdir()  # only now: programs that tidy up the temp folder remove empty folders
        parents.to_parquet(cfg.out_1, index=False)
        stages.run_stage_b(cfg)
        suffix = "_SUBSET" if subset else ""
        on = denoise is not None and denoise.enabled
        return {"ages": pd.read_parquet(work / names.work("ages", "100m")),
                "topics8": pd.read_parquet(work / f"06_topics8_100m{suffix}.parquet"),
                "extend": pd.read_parquet(outputs / f"100m{suffix}.parquet"),
                "denoised": pd.read_parquet(work / names.work("denoise", "100m")) if on else None,
                "model": LinearModel.load(work / "09_denoise_model.npz") if on else None}


@pytest.fixture(scope="module")
def small_pipeline(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
        yield SmallPipeline(tmp_path_factory.mktemp("pipeline"))


@pytest.fixture(scope="module")
def learned_pipeline(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
        yield SmallPipeline(tmp_path_factory.mktemp("learned"), n_squares=100)


def test_switched_off_is_bitwise_identical(small_pipeline):        # ages, topics8, extend on a small fixture
    assert_bitwise_equal(small_pipeline(denoise=None), small_pipeline(denoise=DenoiseConfig()))


def test_only_the_1km_table_carries_the_fine_age_groups(small_pipeline):
    out, parents = small_pipeline(denoise=None)
    assert ages_stage.fine_age_mismatch(parents.columns, "1km", True) is None
    assert ages_stage.fine_age_mismatch(out.columns, "100m", False) is None


def test_margins_still_hold(small_pipeline):
    out, parents = small_pipeline(denoise=DenoiseConfig(enabled=True))
    assert_close(out[AGE_COLS].sum(axis=1), out["POP_TOTAL_100m_adj"], rel=2e-4)
    assert_close(out[SIZE_COLUMNS].sum(axis=1), out[HH_TOTAL_ADJ], rel=2e-4)
    assert_close(out.groupby("GITTER_ID_1km")[SIZE_COLUMNS].sum(), parents[SIZE_COLUMNS_1KM], abs=1e-2)


def test_all_household_tables_share_one_household_total(small_pipeline):
    out, _ = small_pipeline(denoise=DenoiseConfig(enabled=True))
    totals = out[[c for c in out if c.startswith("Insgesamt_Haushalte_") and c.endswith("_adj")]]
    assert totals.shape[1] >= 4
    assert_close(totals.max(axis=1), totals.min(axis=1), rel=1e-3)


def test_published_age_columns_stay_raw(small_pipeline):
    out, _ = small_pipeline(denoise=DenoiseConfig(enabled=True))
    pd.testing.assert_frame_equal(out[AGE_TABLE_COLUMNS], small_pipeline.merged[AGE_TABLE_COLUMNS])


def test_ages_sum_to_the_population_without_any_published_class(small_pipeline):
    out, _ = small_pipeline(denoise=DenoiseConfig(enabled=True), blank_cell=5)
    assert out[AGE_COLS].iloc[5].sum() == pytest.approx(out["POP_TOTAL_100m_adj"].iloc[5], rel=2e-4)


def test_margins_hold_with_learned_regressions(learned_pipeline):
    tables = learned_pipeline.tables(LEARN_FROM_ALL)
    out, parents = tables["extend"], learned_pipeline.parents
    assert tables["model"].coefficients.any(axis=(1, 2)).sum() >= 2  # size classes
    assert_close(out[AGE_COLS].sum(axis=1), out["POP_TOTAL_100m_adj"], rel=2e-4)
    assert_close(out[SIZE_COLUMNS].sum(axis=1), out[HH_TOTAL_ADJ], rel=2e-4)
    assert_close(out.groupby("GITTER_ID_1km")[AGE_COLS].sum(), parents[AGE_COLS], abs=1e-2)
    assert_close(out.groupby("GITTER_ID_1km")[SIZE_COLUMNS].sum(), parents[SIZE_COLUMNS_1KM], abs=1e-2)
    pd.testing.assert_frame_equal(out[AGE_TABLE_COLUMNS], learned_pipeline.merged[AGE_TABLE_COLUMNS])


def test_number_of_processes_does_not_matter(learned_pipeline, monkeypatch):
    one = learned_pipeline.tables(LEARN_FROM_ALL)
    pools = []

    class Recorded(futures.ProcessPoolExecutor):
        def __init__(self, *args, **kwargs):
            pools.append(kwargs["max_workers"])
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(futures, "ProcessPoolExecutor", Recorded)  # the steps import it when they run
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "2")
    two = learned_pipeline.run(LEARN_FROM_ALL)
    assert pools == [2, 2, 2, 2]  # ages, topics8 in two steps, extend
    for name in ("denoised", "ages", "topics8", "extend"):
        assert_bitwise_equal(two[name], one[name])


@pytest.mark.parametrize("pipeline, config", [("small_pipeline", ON), ("learned_pipeline", LEARN_FROM_ALL)])
def test_ipf_gets_the_denoised_values_of_its_own_cells(pipeline, config, monkeypatch, request):
    calls = {}

    def spy(module, name):
        kernel = getattr(module, name)

        def record(*args, **kwargs):
            calls[module.__name__.rpartition(".")[2]] = kwargs | {"child_df": kwargs["child_df"].copy()}
            return kernel(*args, **kwargs)
        monkeypatch.setattr(module, name, record)

    spy(ages_stage, "downscale_single_years")
    spy(topics8, "downscale_topics")
    spy(stages, "downscale_topics")
    tables = request.getfixturevalue(pipeline).run(config, shuffle=True, orphans=True)
    assert tables["model"].coefficients.any() == (pipeline == "learned_pipeline")
    denoised = tables["denoised"].set_index("GITTER_ID_100m")
    with_square = tables["ages"].loc[~tables["ages"]["is_orphan"], "GITTER_ID_100m"].tolist()
    assert len(with_square) == len(denoised) - 12 and with_square != sorted(with_square)

    def check(stage, columns):
        child = calls[stage]["child_df"]
        assert child["GITTER_ID_100m"].tolist() == with_square
        for c in columns:
            source = HH_TOTAL if c in HOUSEHOLD_TOTALS else c
            assert_close(child[c], denoised.loc[with_square, source], rel=1e-6)

    check("ages_stage", AGE_TABLE_COLUMNS)
    check("topics8", SIZE_COLUMNS + HOUSEHOLD_TOTALS[:2])
    check("stages", HOUSEHOLD_TOTALS[2:])

    # Weight 1 for the denoised tables, the weight of today for all others.
    assert calls["ages_stage"]["cfg"].trust_threshold == 0.0
    own = {"Haushaltsgroesse": TrustBlend(w_min=1.0), "Whg_Gebaeudetyp": BLEND_OWN}
    for spec in calls["topics8"]["specs"] + calls["stages"]["specs"]:
        assert spec.blend == own.get(spec.name, BLEND_STD)
    assert BLEND_STD == TrustBlend(w_min=0.40, t_pc=5.0)
    assert all(spec.blend is BLEND_STD for spec in build_topic_specs_for_level("100m"))


def test_row_order_does_not_matter(small_pipeline):
    results = [c for s in SPECS for c in [*s.child_cat_cols, s.child_row_total_col + "_adj"]]
    in_order, shuffled = (small_pipeline.tables(ON, shuffle=s)["extend"].set_index("GITTER_ID_100m")
                          for s in (False, True))
    assert shuffled.index.tolist() != in_order.index.tolist()
    assert_close(shuffled.loc[in_order.index, AGE_COLS + results], in_order[AGE_COLS + results], rel=1e-3, abs=1e-4)


def test_columns_that_change_with_the_switch(small_pipeline):
    """The list in docs/METHOD.md, section 7. For tenure see the next test."""
    off, on = (small_pipeline.tables(d)["extend"] for d in (None, ON))
    household_tables = [s for s in SPECS if s.child_row_total_col in HOUSEHOLD_TOTALS]
    expected = {*AGE_COLS, *(c for s in household_tables for c in s.child_cat_cols),
                *(f"{s.child_row_total_col}_adj" for s in household_tables)}
    assert {c for c in off if not on[c].equals(off[c])} == expected


@pytest.mark.parametrize("dormitory", [True, False])
def test_tenure_columns_that_change_with_the_switch(small_pipeline, tmp_path, monkeypatch, dormitory):
    """At 1 km only through households beyond the rooms table: their square and the quotes filled from it."""
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    off, on = (small_pipeline.tables(d)["extend"] for d in (None, ON))
    enough = off[[HH_TOTAL, HH_TOTAL_ADJ]].min(axis=1) >= 20  # households, to be a dormitory without dwellings
    cell = (on[HH_TOTAL_ADJ] - off[HH_TOTAL_ADJ])[enough].abs().idxmax()
    mixed = off.loc[cell, "GITTER_ID_1km"]
    others = [s for s in small_pipeline.parents.index if s != mixed]
    same_group, other_group, group_without_quote = others[0], others[9], others[-1]
    squares = small_pipeline.parents.reset_index()
    ids = squares["GITTER_ID_1km"]
    squares["GITTER_ID_10km"] = np.select([ids.isin([mixed, *others[:9]]), ids == group_without_quote], ["a", "c"], "b")
    squares[QUOTE_1] = np.where(ids.isin([same_group, other_group, group_without_quote]), 0.0, 60.0)
    squares.loc[ids == mixed, QUOTE_1] = 30.0

    results = []
    for name, cells in (("off", off), ("on", on)):
        cells = cells[["GITTER_ID_1km", "is_orphan", *COUNT_COLS]].assign(**{QUOTE_100: 50.0})
        # the noise of the rooms table alone must not leave households beyond the dwellings
        cells[DWG_100] = cells[[DWG_100, HH_TOTAL]].max(axis=1)
        if dormitory:
            cells.loc[cell, [DWG_100, DWG_ADJ_100]] = 0.0
        cfg = SimpleNamespace(mode="national", out_1=tmp_path / f"{name}_1km.parquet",
                              out_100=tmp_path / f"{name}_100m.parquet", owner_quote_dash_as_zero=False,
                              expected_owners=False)
        squares.to_parquet(cfg.out_1, index=False)
        cells.to_parquet(cfg.out_100, index=False)
        run_tenure(cfg)
        results.append((pd.read_parquet(cfg.out_1).set_index("GITTER_ID_1km"), pd.read_parquet(cfg.out_100)))
    (squares_off, cells_off), (squares_on, cells_on) = results
    changed = {mixed, same_group, group_without_quote} if dormitory else set()
    for c in squares_off:
        different = squares_off.index[squares_off[c] != squares_on[c]]
        assert set(different) == (changed if c in (OWN_1, RENT_1) else set()), c
    assert {c for c in cells_off if not cells_on[c].equals(cells_off[c])} == {HH_TOTAL_ADJ, OWN_100, RENT_100}


def test_tenure_and_vacancy_at_their_defaults_on_denoised_tables(small_pipeline, tmp_path, monkeypatch):
    """Tenure divides the denoised households, vacancy compares the published numbers. Both meet their squares."""
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    (tmp_path / "c.toml").write_text(
        '[data]\ninputs_dir = "in"\noutputs_dir = "out"\nversion_tag = "t_dn"\n[denoise]\nenabled = true\n'
        '[harmonize]\nderived_tenure = true\nderived_vacancy = true\n[stages]\n'
        + "".join(f"{s} = true\n" for s in PRODUCER_STAGES), encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    assert cfg.owner_quote_dash_as_zero and cfg.vacancy_gaps_from_households
    cfg.outputs_dir.mkdir()
    off, on = (small_pipeline.tables(d)["extend"] for d in (None, ON))
    number = np.arange(len(on))
    cells = on[["GITTER_ID_100m", "GITTER_ID_1km", "is_orphan", *COUNT_COLS]].copy()
    # Published: in every second cell as many dwellings as households, in the others three more.
    cells[DWG_100] = cells[HH_TOTAL] + 3 * (number % 2)
    # The owner quote is a number, a dash or not listed, a vacancy rate stands in every fourth cell.
    cells[QUOTE_100] = np.where(number % 3 == 0, 50.0, 0.0)
    cells[VACANCY_100] = np.where(number % 4 == 3, 5.0, 0.0)
    cells[RENTED_100] = np.where(number % 5 == 0, 3.0, 0.0)
    squares = small_pipeline.parents[[DWG_ADJ_1, HH_TOTAL_ADJ.replace("_100m-", "_1km-")]].reset_index()
    published = cells.groupby("GITTER_ID_1km")[[DWG_100, HH_TOTAL]].sum().loc[squares["GITTER_ID_1km"]]
    squares[[DWG_1, HH_1]] = published.to_numpy()
    with_rate = np.arange(len(squares)) % 2 == 0
    squares = squares.assign(GITTER_ID_10km="T", **{
        QUOTE_1: np.where(np.arange(len(squares)) == 1, 0.0, 30.0), VACANCY_1: np.where(with_rate, 4.0, 0.0),
        RENTED_1: 3.0})
    dashes = {"100m": cells["GITTER_ID_100m"][number % 3 == 1], "1km": squares["GITTER_ID_1km"][1:2]}
    monkeypatch.setattr("cleancensus.tenure.dash_cells", lambda cfg, level, feature: pd.Index(dashes[level]))
    squares.to_parquet(cfg.out_1, index=False)
    cells.to_parquet(cfg.out_100, index=False)
    run_tenure(cfg)
    run_vacancy(cfg)
    out, out_1 = pd.read_parquet(cfg.out_100), pd.read_parquet(cfg.out_1).set_index("GITTER_ID_1km")
    assert read_fit(cfg.out_100) == {"owner_quote_dash_as_zero": True, "expected_owners": True,
                                          "vacancy_gaps_from_households": True}

    assert_close(out[OWN_100] + out[RENT_100], on[HH_TOTAL_ADJ], abs=1e-3)
    assert (on[HH_TOTAL_ADJ] - off[HH_TOTAL_ADJ]).abs().max() > 1
    assert_close(out[OCC_100] + out[VAC_100], on[DWG_ADJ_100], abs=1e-3)
    sums = out.groupby("GITTER_ID_1km")[[OWN_100, RENT_100, OCC_100, VAC_100]].sum()
    assert_close(sums.to_numpy(), out_1.loc[sums.index, [OWN_1, RENT_1, OCC_1, VAC_1]].to_numpy(), abs=1e-2)

    # A cell without a rate and with equal published numbers holds next to nothing, although its adjusted numbers
    # differ. Small cells follow their square in part, so they are left out.
    large = (out[DWG_ADJ_100] >= 10) & (out[VACANCY_100] == 0)
    equal, more = (large & (number % 2 == rest) for rest in (0, 1))
    assert (out[HH_TOTAL_ADJ] - out[DWG_ADJ_100])[equal].abs().min() > 1e-3
    assert equal.sum() >= 5 and more.sum() >= 5
    assert out.loc[equal, VAC_100].max() < 0.1 < out.loc[more, VAC_100].min()


def test_raw_household_totals_stay_raw(small_pipeline):
    out, _ = small_pipeline(denoise=ON)
    pd.testing.assert_frame_equal(out[HOUSEHOLD_TOTALS], small_pipeline.merged[HOUSEHOLD_TOTALS])


@pytest.mark.parametrize("stage", ["topics8", "extend"])
def test_subset_files_keep_raw_totals_and_columns(small_pipeline, stage):
    off, on = (small_pipeline.tables(d, subset=True)[stage] for d in (None, ON))
    assert 0 < len(on) < len(small_pipeline.merged)
    assert_bitwise_equal(on.dtypes, off.dtypes)
    raw = [c for c in on if not c.endswith("_adj") and c not in {k for s in SPECS for k in s.child_cat_cols}]
    assert set(HOUSEHOLD_TOTALS) & set(raw)
    assert_bitwise_equal(on[raw], off[raw])
    assert not on.equals(off)


def test_subset_switched_off_is_bitwise_identical(small_pipeline):
    assert_bitwise_equal(small_pipeline.tables(None, subset=True), small_pipeline.tables(DenoiseConfig(), subset=True))


def test_orphans_are_unchanged_by_the_switch(small_pipeline):
    off, on = (small_pipeline.tables(d, orphans=True)["extend"] for d in (None, ON))
    orphan = off["is_orphan"]
    assert orphan.sum() == 12
    categories = [c for s in SPECS for c in s.child_cat_cols]
    others = [c for c in off if c not in categories]
    assert_bitwise_equal(on.loc[orphan, others], off.loc[orphan, others])  # AGE_* are empty in both
    for total in HOUSEHOLD_TOTALS:
        assert_close(on.loc[orphan, total + "_adj"], on.loc[orphan, total])
    # Orphans without any published category take the shares of all other cells, which
    # are the 1 km margins up to the rounding of the IPF.
    assert_close(on.loc[orphan, categories], off.loc[orphan, categories], rel=1e-4)
    assert not on.loc[~orphan, categories].equals(off.loc[~orphan, categories])


@pytest.mark.filterwarnings("ignore:Setting an item of incompatible dtype")
def test_integer_columns_do_not_truncate_the_denoised_values(small_pipeline):
    whole, fractional = (small_pipeline.tables(ON, subset=True, integers=i) for i in (True, False))
    assert whole["ages"][AGE_TABLE_COLUMNS[0]].dtype == whole["topics8"][HH_TOTAL].dtype == np.int64
    assert_close(whole["ages"][AGE_COLS], fractional["ages"][AGE_COLS], rel=1e-6)
    for stage in ("topics8", "extend"):
        columns = [c for c in fractional[stage] if c.endswith("_adj") or c in SIZE_COLUMNS]
        assert_close(whole[stage][columns], fractional[stage][columns], rel=1e-4, abs=1e-5)


def test_apply_denoised_turns_integer_columns_into_floats(tmp_path):
    pd.DataFrame({"GITTER_ID_100m": ["a", "b"], HH_TOTAL: [3.4, 7.6]}).to_parquet(
        tmp_path / names.work("denoise", "100m"))
    frame = pd.DataFrame({"GITTER_ID_100m": ["b", "a"], HH_TOTAL: [8, 3]})
    out = apply_denoised(frame, SimpleNamespace(work_dir=tmp_path), [HH_TOTAL])
    assert out[HH_TOTAL].tolist() == [7.6, 3.4]


def test_narrow_age_classes_are_refused(small_pipeline):
    """They have no denoised values, so weight 1 would go to the published ones."""
    column = "Unter3_Alter_INFR_100m-Gitter"
    with pytest.raises(ValueError, match=column):
        small_pipeline.run(ON, extra_column=column)
    small_pipeline.run(None, extra_column=column)
