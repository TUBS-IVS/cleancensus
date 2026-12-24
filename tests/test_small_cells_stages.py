"""The four fitting stages with hidden cells filled and shared household groups (docs/METHOD.md, "Inhabited
cells without published households" and "Shared household groups").

One 10 km square runs through ``topics8`` and ``extend``: k1 has published and hidden cells, k2 only a home
and an empty cell, k3 is hidden itself, "gone" has no row in the 1 km table.
"""
from __future__ import annotations

import shutil
from dataclasses import replace
from functools import cache

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from cleancensus import names, stages, topics8
from cleancensus.building_types import MAX_HIDDEN
from cleancensus.config import PRODUCER_STAGES, load_config
from cleancensus.consistency import audit
from cleancensus.denoise_stage import apply_denoised
from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.hidden_cells import SIZES, TOTALS, is_filled
from cleancensus.hierarchy import HIERARCHICAL_TOPICS
from cleancensus.plausibility import HH_RAW, POP, SIZE_COLS, UNPUBLISHED
from cleancensus.shared_groups import family_columns, is_shared, living_columns
from cleancensus.topics import build_new_topic_specs
from tests._bitwise import assert_bitwise_equal
from tests.reference import stages_4c25742, topics8_2116448
from tests.test_denoise_integration import ON as DENOISE
from tests.test_denoise_integration import SmallPipeline

BUILDINGS = ["Geb_Gebaeudetyp", "Geb_AnzahlWohnungen", "Geb_Baujahr", "Geb_Energietraeger"]
TOPICS = [*BUILDINGS, "Whg_Gebaeudetyp", "Whg_Heizungsart", "HH_Seniorenstatus", "HH_Familientyp",
          "Pers_StaatsangGruppen", "Pers_Religion", "Fam_Groesse", "Fam_TypNachKindern"]
NOW, FORMER = (topics8, stages), (topics8_2116448, stages_4c25742)
LEVELS = {"1km": "GITTER_ID_10km", "100m": "GITTER_ID_1km"}     # level -> the square a row belongs to
RULES = ("singles", "single_parents", "couples", "multi_person_without_nuclear_family")

# residents, households (one person, couples, single parents, others), families, dwellings, buildings
REGION = {("T",): (230, (33, 42, 9, 6), 51, 92, 41)}
SQUARES = {("T", "k1"): (181, (22, 34, 6, 4), 40, 68, 31), ("T", "k2"): (40, (10, 6, 3, 1), 9, 20, 8),
           ("T", "k3"): (5, (0, 0, 0, 0), 0, 0, 0)}
CELLS = {("k1", "three"): (8, (0, 3, 0, 0), 3, 3, 3), ("k1", "large"): (130, (20, 30, 6, 4), 36, 62, 25),
         ("k1", "small"): (3, (0, 0, 0, 0), 0, 0, 0), ("k1", "home"): (40, (0, 0, 0, 0), 0, 0, 0),
         ("k1", "flats"): (4, (0, 0, 0, 0), 0, 3, 0),       # only the dwellings are published
         ("k2", "home"): (40, (0, 0, 0, 0), 0, 0, 0), ("k2", "empty"): (0, (0, 0, 0, 0), 0, 0, 0),
         ("k3", "small"): (5, (0, 0, 0, 0), 0, 0, 0),
         ("gone", "seven"): (14, (3, 4, 0, 0), 4, 7, 5), ("gone", "singles"): (14, (3, 4, 0, 0), 4, 7, 5),
         ("gone", "small"): (3, (0, 0, 0, 0), 0, 0, 0)}
# Groups that a table does not publish although another one does.
UNLISTED = {("T",): {"Lebensform": (4, 5)}, ("T", "k2"): {"Haushaltsgroesse": (0,), "Lebensform": (0,)},
            ("k1", "large"): {"HH_Familientyp": (0,)},
            ("gone", "seven"): {"Haushaltsgroesse": (0,), "Lebensform": (0,)},
            ("gone", "singles"): {"Haushaltsgroesse": (1, 2, 3, 4, 5)}}


def all_specs(level):
    return build_topic_specs_for_level(level) + build_new_topic_specs(level, names=TOPICS)


def residents(level):
    return f"Einwohner_Bevoelkerungszahl_{level}-Gitter"


def _classes(name, count, row):
    people, (singles, pairs, parents, others), families, dwellings, buildings = row
    rest = pairs + parents + others
    if name == "Haushaltsgroesse":
        return [singles, *rest * np.array([0.50, 0.25, 0.15, 0.07, 0.03])]
    if name == "Lebensform":
        return [singles, 0.8 * pairs, 0, 0.2 * pairs, 0.75 * parents, 0.25 * parents, others]
    if name == "HH_Familientyp":
        return [singles, 0.6 * pairs, 0.4 * pairs, parents, others]
    if name in HIERARCHICAL_TOPICS:
        return people * np.array([0.8, 0.2, 0.08, 0.06, 0.04, 0.02])
    total = (singles + rest if name.startswith("HH_") else people if name.startswith("Pers_") or name == "Familienstand"
             else families if name.startswith("Fam_") else buildings if name in (*BUILDINGS, "Heizungsart")
             else dwellings)
    shares = np.arange(count, 0, -1.0)
    return total * np.roll(shares, people % 3) / shares.sum()


def table(rows, level):
    """The published tables of one level; unpublished numbers are missing."""
    out = []
    for key, row in rows.items():
        values = {residents(level): row[0]}
        for spec in all_specs("1km"):
            cats = np.array(_classes(spec.name, len(spec.child_cat_cols), row), dtype=float)
            total = cats[:2].sum() if spec.name in HIERARCHICAL_TOPICS else cats.sum()
            cats[list(UNLISTED.get(key, {}).get(spec.name, ()))] = 0
            values[spec.child_row_total_col] = total
            values.update(zip(spec.child_cat_cols, cats))
        out.append(values)
    frame = pd.DataFrame(out).rename(columns=lambda c: c.replace("_1km-", f"_{level}-")).astype(float)
    return frame.replace(0.0, np.nan)


def _write_inputs(cfg, without):
    region = table(REGION, "10km").assign(GITTER_ID_10km="T")
    squares = table(SQUARES, "1km").assign(GITTER_ID_10km="T", GITTER_ID_1km=[k for _, k in SQUARES])
    cells = table(CELLS, "100m").assign(
        GITTER_ID_100m=[".".join(c) for c in CELLS], GITTER_ID_1km=[k for k, _ in CELLS],
        is_orphan=[k == "gone" for k, _ in CELLS], Land=3, Regierungsbezirk=1,
        Kreis=[2 if k == "k2" else 1 for k, _ in CELLS], untouched=1.5)
    cells[POP] = cells[residents("100m")].fillna(0)
    cfg.work_dir.mkdir()
    for stage, level, frame in (("ages", "10km", region), ("ages", "1km", squares), ("gender", "100m", cells),
                                ("regiostar", "100m", cells)):
        frame.drop(columns=[c for c in frame if c.startswith(without)]).to_parquet(
            cfg.work_dir / names.work(stage, level), index=False)
    # What the noise correction gives: other numbers in the published cells, none in the hidden ones.
    denoised = cells[["GITTER_ID_100m"]].assign(**{c: cells[c].fillna(0) * 1.05 for c in SIZE_COLS})
    denoised[SIZE_COLS[0]] += 0.2 * (cells[HH_RAW] > 0)
    denoised[HH_RAW] = denoised[SIZE_COLS].sum(axis=1)
    denoised.to_parquet(cfg.work_dir / names.work("denoise", "100m"), index=False)


def config(root, *, fill, shared, denoise=False, topics=TOPICS, more=""):
    (root / "c.toml").write_text((
        f'[data]\ninputs_dir = "data/in"\noutputs_dir = "data/out"\nversion_tag = "{"t_dn" if denoise else "t"}"\n'
        f"[harmonize]\ntopics = {topics}\nfill_hidden_cells = {fill}\nshared_household_groups = {shared}\n"
        f"residents_outside_households = false\n{more}"
        f"[denoise]\nenabled = {denoise}\n[stages]\n"
        + "".join(f"{stage} = true\n" for stage in PRODUCER_STAGES))
        .replace("'", '"').replace("True", "true").replace("False", "false"), encoding="utf-8")
    return load_config(root / "c.toml")


def _run_topics8(cfg, module=topics8):
    module.run_topics8_1km_stage(cfg)
    module.run_topics8_100m_stage(cfg)
    shutil.copy(cfg.work_dir / names.work("topics8", "100m"), cfg.work_dir / names.work("regiostar", "100m"))


def _run_extend(cfg, module=stages):
    module.run_stage_a(cfg)
    module.run_stage_b(cfg)


def run(root, *, fill=True, shared=True, modules=NOW, without=(), **kw):
    """All output files of a national run and of the 100 m stages for the squares k1, k3 and "gone"."""
    root.mkdir(parents=True)
    cfg = config(root, fill=fill, shared=shared, **kw)
    (root / "data").mkdir(exist_ok=True)
    _write_inputs(cfg, tuple(without))
    _run_topics8(cfg, modules[0])
    _run_extend(cfg, modules[1])
    subset = replace(cfg, mode="subset", ars_prefixes=["03101"])
    modules[0].run_topics8_100m_stage(subset)
    modules[1].run_stage_b(subset)
    work, out = cfg.work_dir, cfg.out_100
    paths = {"topics8/1km": work / names.work("topics8", "1km"), "topics8/100m": work / names.work("topics8", "100m"),
             "topics8/subset": work / "06_topics8_100m_SUBSET.parquet", "extend/1km": cfg.out_1, "extend/100m": out,
             "extend/subset": out.with_name(out.stem + "_SUBSET.parquet")}
    return cfg, {name: pd.read_parquet(path) for name, path in paths.items()}


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    """``runs(fill=…, shared=…, denoise=…, modules=…)`` runs every combination once."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
        root = tmp_path_factory.mktemp("small_cells")
        number = iter(range(100))
        yield cache(lambda **kw: run(root / str(next(number)), **kw))


@pytest.fixture(autouse=True)
def _one_worker(monkeypatch):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")


def by_cell(frame):
    """The rows under the names of CELLS or SQUARES."""
    ids = (frame["GITTER_ID_100m"].str.split(".").map(tuple) if "GITTER_ID_100m" in frame
           else frame["GITTER_ID_1km"].map(lambda k: ("T", k)))
    return frame.set_index(pd.MultiIndex.from_tuples(ids))


def totals(level, prefix="Insgesamt_"):
    return [s.child_row_total_col for s in all_specs(level) if s.child_row_total_col.startswith(prefix)]


def adjusted(frame, level, topic):
    (spec,) = [s for s in all_specs(level) if s.name == topic]
    return frame[f"{spec.child_row_total_col}_adj"]


# --- switches off --------------------------------------------------------------------------

@pytest.mark.parametrize("denoise", [False, True])
def test_without_the_switches_the_former_files_come_out(runs, denoise):
    """Every column of every file, bit by bit, against the stages before the rules."""
    _, now = runs(fill=False, shared=False, denoise=denoise)
    _, former = runs(fill=False, shared=False, denoise=denoise, modules=FORMER)
    for name in former:
        assert_bitwise_equal(now[name], former[name], name)


def test_without_the_switches_no_new_column_is_read(runs, tmp_path):
    """Neither the published residents nor the family types; ``run_topics8_*`` are off unless told otherwise."""
    topics = [t for t in TOPICS if t != "HH_Familientyp"]
    without = ("Einwohner_", *(c.split("_1km-")[0] for c in family_columns("1km")))
    _, full = runs(fill=False, shared=False, denoise=False)
    cfg, less = run(tmp_path / "less", fill=False, shared=False, topics=topics, without=without)
    for name, frame in less.items():
        assert_bitwise_equal(frame, full[name][frame.columns], name)
    work = cfg.work_dir
    ages = [work / names.work("ages", level) for level in ("10km", "1km")]
    topics8.run_topics8_1km(*ages, tmp_path / "1km.parquet")
    topics8.run_topics8_100m(tmp_path / "1km.parquet", work / names.work("gender", "100m"), tmp_path / "100m.parquet")
    for level in LEVELS:
        assert_bitwise_equal(pd.read_parquet(tmp_path / f"{level}.parquet"), less[f"topics8/{level}"], level)


# --- switches on ---------------------------------------------------------------------------

@pytest.mark.parametrize("denoise", [False, True])
def test_hidden_cells_hold_what_is_expected_there(runs, denoise):
    cfg, files = runs(denoise=denoise)
    cells, squares = by_cell(files["extend/100m"]), by_cell(files["extend/1km"])
    small = cells.loc[("k1", "small")]
    households = small[[f"{c}_adj" for c in totals("100m", "Insgesamt_Haushalte_")]].astype(float)
    assert len(households) == 4 and households.min() > 0.9
    np.testing.assert_allclose(households, households.iloc[0], rtol=1e-6)
    for topic in ("Raeume", "Wohnflaeche", "Energietraeger", "Whg_Gebaeudetyp", "Whg_Heizungsart", "Heizungsart",
                  *BUILDINGS, "Fam_Groesse", "Fam_TypNachKindern"):
        assert adjusted(small, "100m", topic) > 0.5, topic
        assert adjusted(cells.loc[("k1", "home")], "100m", topic) == 0, topic
    # The mix is that of the rule, not of the square: 0.165 of 1.160 households have one person, 31 % in k1.
    np.testing.assert_allclose(small[SIZE_COLS].astype(float) / households.iloc[0],
                               np.array(SIZES[0]) / TOTALS["households"][0], atol=0.03)
    size = f"{HH_RAW}_adj"
    assert cells.loc[("k1", "home"), size] == 0
    # A square without published cells still spreads its households evenly.
    assert cells.loc[("k2", "home"), size] == cells.loc[("k2", "empty"), size] == pytest.approx(
        squares.loc[("T", "k2"), size.replace("_100m-", "_1km-")] / 2)
    # A square that is hidden itself is filled like a cell, and its cell takes all of it.
    square = squares.loc[("T", "k3"), size.replace("_100m-", "_1km-")]
    assert square == pytest.approx(TOTALS["households"][2] * 90 / (86 + TOTALS["households"][2]))
    assert cells.loc[("k3", "small"), size] == pytest.approx(square)
    for level, path in (("1km", cfg.out_1), ("100m", cfg.out_100)):
        assert is_filled(path, level) and is_shared(path, level)
    # Rows without a square are not filled, but completed: only the family type lists the three single persons.
    assert (cells.loc[("gone", "small"), [f"{c}_adj" for c in totals("100m") if "Bevoelkerung" not in c]] == 0).all()
    assert cells.loc[("gone", "seven"), SIZE_COLS[0]] == pytest.approx(3)


@pytest.mark.parametrize("denoise", [False, True])
def test_the_sums_of_the_squares_hold(runs, denoise):
    _, files = runs(denoise=denoise)
    region = table(REGION, "10km").fillna(0)
    for level, square in LEVELS.items():
        inside = files[f"extend/{level}"].query("GITTER_ID_1km != 'gone'")
        for spec in all_specs(level):
            total = f"{spec.child_row_total_col}_adj"
            kinds = spec.child_cat_cols[:2] if spec.name in HIERARCHICAL_TOPICS else spec.child_cat_cols
            np.testing.assert_allclose(inside[kinds].sum(axis=1), inside[total], atol=1e-3, err_msg=spec.name)
            sums = inside.groupby(square)[[total, *spec.child_cat_cols]].sum()
            if level == "1km":
                wanted = region[[total.replace("_1km-Gitter_adj", "_10km-Gitter"), *spec.parent_cat_cols]].copy()
                if spec.name == "Lebensform":       # only the family type lists the single parents
                    wanted[spec.parent_cat_cols[4:6]] = 9 * np.array([0.808, 0.192])
            else:
                squares = files["extend/1km"].set_index("GITTER_ID_1km").loc[sums.index]
                wanted = squares[[total.replace("_100m-", "_1km-"), *spec.parent_cat_cols]]
            np.testing.assert_allclose(sums, wanted, atol=1e-3, err_msg=f"{level} {spec.name}")


@pytest.mark.parametrize("denoise", [False, True])
def test_published_numbers_and_columns_stay(runs, denoise):
    _, on = runs(denoise=denoise)
    _, off = runs(fill=False, shared=False, denoise=denoise)
    fitted = {c for level in LEVELS for s in all_specs(level)
              for c in (*s.child_cat_cols, f"{s.child_row_total_col}_adj")}
    for name in off:
        assert on[name].columns.tolist() == off[name].columns.tolist(), name
        kept = [c for c in off[name] if c not in fitted]
        assert set(totals("1km" if "1km" in name else "100m", "Insgesamt_Haushalte_Groesse")) <= set(kept)
        assert (UNPUBLISHED in kept) == (name in ("extend/100m", "extend/subset"))
        assert_bitwise_equal(on[name][kept], off[name][kept], name)
    # The subset files hold no more than their stage needs. The national ones stream every column of the input.
    assert residents("100m") not in on["topics8/subset"] and residents("100m") not in on["extend/subset"]
    assert not set(family_columns("100m")) & set(on["topics8/subset"])
    assert not set(living_columns("100m")) & set(on["extend/subset"])


@pytest.mark.parametrize("denoise", [False, True])
def test_a_subset_has_the_numbers_of_the_country(runs, denoise):
    _, files = runs(denoise=denoise)
    for stage in ("topics8", "extend"):
        subset, cells = files[f"{stage}/subset"], files[f"{stage}/100m"]
        cells = cells[cells["GITTER_ID_1km"] != "k2"].reset_index(drop=True)
        inside = (cells["GITTER_ID_1km"] != "gone").to_numpy()       # the others follow the mix of all cells of the run
        fitted = [c for c in subset if c.startswith("Insgesamt_") or c in SIZE_COLS]
        np.testing.assert_allclose(subset.loc[inside, fitted].astype(float), cells.loc[inside, fitted].fillna(0).astype(
            float), rtol=1e-6, atol=1e-6)


@pytest.mark.parametrize("denoise", [False, True])
def test_the_household_tables_agree_in_every_row(runs, denoise):
    """Also in the cells without a square."""
    _, files = runs(denoise=denoise)
    report = audit(files["extend/100m"], files["extend/1km"], stage="candidate")
    found = report[report["rule"].isin(RULES) & report["level"].isin(["1km", "100m"])]
    assert found.groupby("level").size().to_dict() == {"1km": 5, "100m": 5}     # one-person households in two tables
    assert (found["status"] == "pass").all(), found.iloc[:, :8]
    assert found["checked"].tolist() == found["level"].map({"1km": len(SQUARES), "100m": len(CELLS)}).tolist()


@pytest.mark.parametrize("fill, shared", [(True, False), (False, True)])
def test_each_switch_works_on_its_own(runs, fill, shared):
    cfg, _ = runs(fill=fill, shared=shared)
    for level, path in (("1km", cfg.out_1), ("100m", cfg.out_100)):
        assert is_filled(path, level) is fill and is_shared(path, level) is shared


def test_the_fit_gets_the_completed_and_filled_numbers(tmp_path, monkeypatch):
    """The noise correction leaves nothing in a hidden cell, which is filled then. A published cell that it sets
    to 0 is not hidden. Published dwellings say more about the buildings than the residents do."""
    calls = {}
    for module in NOW:
        for fit in ("downscale_topics", "downscale_shared"):
            def record(*args, _stage=module.__name__.rpartition(".")[2], _real=getattr(module, fit), **kwargs):
                calls.setdefault(_stage, []).append(kwargs["child_df"].copy())
                return _real(*args, **kwargs)
            monkeypatch.setattr(module, fit, record)
        monkeypatch.setattr(module, "apply_denoised", lambda *args: _without_three(apply_denoised(*args)))
    run(tmp_path / "x", denoise=True)
    households, buildings = TOTALS["households"], TOTALS["buildings"]
    for stage in ("topics8", "stages"):
        squares, cells = map(by_cell, calls[stage][:2])
        household = totals("100m", "Insgesamt_Haushalte_")[slice(0, 2) if stage == "topics8" else slice(2, 4)]
        for cell, expected in (("small", households[0]), ("home", 0), ("three", 0), ("large", 60 * 1.05 + 0.2)):
            np.testing.assert_allclose(cells.loc[("k1", cell), household].astype(float), expected, rtol=1e-6)
        assert squares.loc[("T", "k3"), household[0].replace("_100m-", "_1km-")] == households[2]
    building = "Insgesamt_Gebaeude_Geb_Gebaeudetyp_Groesse_{}-Gitter"
    assert squares.loc[("T", "k3"), building.format("1km")] == pytest.approx(buildings[2])
    assert cells.loc[("k1", "small"), building.format("100m")] == pytest.approx(buildings[0])
    assert cells.loc[("k1", "flats"), building.format("100m")] == MAX_HIDDEN
    squares = by_cell(calls["topics8"][0])
    assert squares.loc[("T", "k2"), SIZE_COLS[0].replace("_100m-", "_1km-")] == 10      # listed by the family type only


def _without_three(frame):
    names_ = frame["GITTER_ID_100m"]
    hidden = names_.str.endswith(("small", "home"))
    household = [c for c in frame if c.startswith("Insgesamt_Haushalte_") and c.endswith("-Gitter")]
    assert hidden.sum() >= 3 and len(household) >= 2 and (frame.loc[hidden, household] == 0).all(axis=None)
    frame.loc[names_ == "k1.three", household] = 0
    return frame


def test_all_building_tables_have_the_same_buildings_without_the_rule_for_types(tmp_path):
    _, files = run(tmp_path / "x", more="building_types_from_dwellings = false\n")
    for level in LEVELS:
        rows = files[f"extend/{level}"]
        same = np.column_stack([adjusted(rows, level, topic) for topic in (*BUILDINGS, "Heizungsart")])
        assert same.min(axis=1).tolist() == pytest.approx(same.max(axis=1).tolist(), rel=1e-6)
        assert (by_cell(rows).index[same.max(axis=1) > 0].isin([("k1", "small"), ("T", "k3")])).any()


# --- what a rule needs ---------------------------------------------------------------------

def test_person_tables_need_none_of_the_columns(runs, tmp_path):
    finished, _ = runs(denoise=False)
    shutil.copytree(finished.work_dir, tmp_path / "data/work")
    cfg = config(tmp_path, fill=True, shared=True, topics=["Pers_Religion"])
    for level, path in (("1km", cfg.resolved_path_1), ("100m", cfg.resolved_path_100)):
        frame = pd.read_parquet(path)
        frame.drop(columns=[residents(level), *living_columns(level)]).to_parquet(path, index=False)
    _run_extend(cfg)
    cells = pd.read_parquet(cfg.out_100)
    (spec,) = build_new_topic_specs("100m", names=["Pers_Religion"])
    total = cells[f"{spec.child_row_total_col}_adj"]
    assert total.sum() > 200
    np.testing.assert_allclose(cells[spec.child_cat_cols].sum(axis=1), total, atol=1e-3)


FILL, SHARED = "fill_hidden_cells", "shared_household_groups"
READS = {(0, "10km"): "ages", (0, "1km"): "ages", (0, "100m"): "gender",         # input of topics8 and of extend
         (1, "1km"): "topics8", (1, "100m"): "regiostar"}
STAGES = [(0, "1km"), (0, "100m"), (1, "1km"), (1, "100m")]
START = {(0, "1km"): topics8.run_topics8_1km_stage, (0, "100m"): topics8.run_topics8_100m_stage,
         (1, "1km"): stages.run_stage_a, (1, "100m"): stages.run_stage_b}
CLASS = ("3Raeume_Wohnungen_nach_Zahl_der_Raeume_{}-Gitter", "a3Personen_Grosse_Kernfamilie_bis6undmehrPers_{}-Gitter")
NEEDED = [*((reader, level, column, FILL) for reader, level in STAGES
            for column in (residents(level), CLASS[reader].format(level))),
          *((0, level, column, SHARED) for level in ("10km", "1km", "100m") for column in (
              family_columns(level)[1], f"1_Person_Groesse_des_privaten_Haushalts_{level}-Gitter",
              f"AlleinerzVaeter_Typ_priv_HH_Lebensform_{level}-Gitter")),
          *((1, level, living_columns(level)[-1], SHARED) for level in LEVELS)]


def _refused(cfg, monkeypatch, reader, level):
    """The message with which the stage stops before it computes. The 10 km table is read by the 1 km stage."""
    for step in ("normalize_parent_categories_for_specs", "apply_adj_for_all_topics"):
        monkeypatch.setattr(NOW[reader], step, lambda *args, **kwargs: pytest.fail("the stage already computes"))
    with pytest.raises(ValueError) as error:
        START[reader, "1km" if level == "10km" else level](cfg)
    return str(error.value)


@pytest.mark.parametrize("reader, level, column, switch", NEEDED,
                         ids=[f"{('topics8', 'extend')[n[0]]}-{n[2].removesuffix('-Gitter')}" for n in NEEDED])
def test_a_missing_column_stops_the_stage_before_it_computes(runs, tmp_path, monkeypatch, reader, level, column,
                                                             switch):
    """Each rule names what it lacks, also without the other one."""
    finished, _ = runs(denoise=False)
    shutil.copytree(finished.work_dir, tmp_path / "data/work")
    shutil.copytree(finished.outputs_dir, tmp_path / "data/out")
    cfg = config(tmp_path, fill=switch == FILL, shared=switch == SHARED)
    path = cfg.work_dir / names.work(READS[reader, level], level)
    assert column in pq.read_schema(path).names
    pd.read_parquet(path).drop(columns=column).to_parquet(path, index=False)
    message = _refused(cfg, monkeypatch, reader, level)
    assert all(text in message for text in (str(path), repr(column), f"{switch} = false"))


@pytest.mark.parametrize("reader, level", STAGES, ids=["topics8-1km", "topics8-100m", "extend-1km", "extend-100m"])
def test_the_output_of_an_earlier_run_is_no_input(runs, tmp_path, monkeypatch, reader, level):
    """Without the rule its hidden cells got an adjusted total of 0, which would stay although the rule is on."""
    finished, files = runs(fill=False, shared=False, denoise=False)
    shutil.copytree(finished.work_dir, tmp_path / "data/work")
    shutil.copytree(finished.outputs_dir, tmp_path / "data/out")
    # The rule for the buildings by type refuses such a file too, but only with its own topic.
    cfg = config(tmp_path, fill=True, shared=False, more="building_types_from_dwellings = false\n")
    path = cfg.work_dir / names.work(READS[reader, level], level)
    files[f"{('topics8', 'extend')[reader]}/{level}"].to_parquet(path, index=False)
    message = _refused(cfg, monkeypatch, reader, level)
    assert all(text in message for text in (str(path), "output of an earlier run (it has ", f"{FILL} = false"))


# --- with the denoise stage ----------------------------------------------------------------

@pytest.fixture(scope="module")
def denoised_census(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
        census = SmallPipeline(tmp_path_factory.mktemp("census"), small_cells=True)
        yield census, census.run(DENOISE, orphans=True)


def test_a_denoised_census_is_filled_and_its_tables_agree(denoised_census):
    """The real correction sets hidden cells to 0. All cells of the first square have no 1 km row."""
    census, tables = denoised_census
    cells = tables["extend"]
    small = (cells[residents("100m")].between(1, 20) & ~(cells[HH_RAW] > 0)).to_numpy()
    inside = ~cells["is_orphan"].to_numpy()
    assert (small & inside).sum() >= 3 and (~inside).sum() == 12
    denoised = tables["denoised"].set_index("GITTER_ID_100m").loc[cells["GITTER_ID_100m"], HH_RAW].to_numpy()
    assert (denoised[small] == 0).all()
    size = f"{HH_RAW}_adj"
    assert (cells.loc[small & inside, size] > 0.5).all() and (cells.loc[~inside & small, size] == 0).all()

    report = audit(cells, census.parents.reset_index(), stage="candidate")
    found = report[report["rule"].isin(RULES) & (report["level"] == "100m")]
    assert len(found) == 5 and (found["status"] == "pass").all(), found.iloc[:, :8]
    assert (found["checked"] == len(cells)).all()
    np.testing.assert_allclose(cells[inside].groupby("GITTER_ID_1km")[size].sum(),
                               census.parents[size.replace("_100m-", "_1km-")].iloc[1:], atol=1e-2)
    published = totals("100m", "Insgesamt_Haushalte_")
    assert_bitwise_equal(cells[published], census.merged[published])
