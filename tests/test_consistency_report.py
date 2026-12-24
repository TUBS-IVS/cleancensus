"""The consistency report at the end of sanity: block-wise summary, file, log, switches."""
import logging

import numpy as np
import pandas as pd
import pytest

from cleancensus import consistency
from cleancensus import plausibility as pl
from cleancensus.config import load_config
from cleancensus.sanity import run_sanity

TOPICS = ("Geburtsland", "Pers_Staatsangehoerigkeit", "Geb_Gebaeudetyp", "Whg_Gebaeudetyp")
LISTS = ["affected_ids", "differences", "missing_ids", "invalid_ids"]
REPORT_COLUMNS = ["level", "topic", "rule", "guaranteed", "status", "checked",
                  "violations", "at_least_one", "absolute_sum", "maximum"]


def _catalog(level):
    return consistency._catalog(level)


def _catalog_columns(level):
    return [c for cats, total in _catalog(level).values() for c in (*cats, total + "_adj")
            if c in _cells(level, ["x"], birth=[1] * 6).columns]


def _fill(frame, level, topic, values, total):
    cats, total_col = _catalog(level)[topic]
    for col, value in zip(cats, values, strict=True):
        frame[col] = value
    frame[total_col + "_adj"] = total
    return frame


def _cells(level, ids, *, birth, citizen=(4.0, 1.0), buildings=2.0, dwellings=3.0):
    """One row per id; every topic is consistent unless the caller says otherwise."""
    frame = pd.DataFrame({f"GITTER_ID_{level}": ids})
    n = len(frame)
    _fill(frame, level, "Geburtsland", np.tile(birth, (n, 1)).T.tolist(), birth[0] + birth[1])
    _fill(frame, level, "Pers_Staatsangehoerigkeit", np.tile(citizen, (n, 1)).T.tolist(), sum(citizen))
    size = len(_catalog(level)["Geb_Gebaeudetyp"][0])
    size = len(_catalog(level)["Geb_Gebaeudetyp"][0])
    for topic, count in (("Geb_Gebaeudetyp", buildings), ("Whg_Gebaeudetyp", dwellings)):
        _fill(frame, level, topic, [np.full(n, count)] + [np.zeros(n)] * (size - 1), count)
    return frame


def _two_levels(n_squares=5, cells_per_square=(2, 3, 0, 2, 1), orphans=2, broken=True):
    squares = [f"S{i}" for i in range(n_squares)]
    birth = [6.0, 4.0, 1.0, 1.0, 1.0, 1.0]
    rows = []
    for square, count in zip(squares, cells_per_square):
        rows += [(f"{square}_c{j}", square) for j in range(count)]
    rows += [("orphan_none", None), ("orphan_unknown", "S99")][:orphans]
    cells = _cells("100m", [r[0] for r in rows], birth=birth)
    cells["GITTER_ID_1km"] = [r[1] for r in rows]
    # the squares are the sums of their cells; a square without cells keeps the values of one cell
    parents = _cells("1km", squares, birth=birth)
    for column in _catalog_columns("1km"):
        child = column.replace("1km-Gitter", "100m-Gitter")
        sums = cells.groupby("GITTER_ID_1km")[child].sum()
        parents[column] = parents["GITTER_ID_1km"].map(sums).fillna(parents[column])
    if broken:
        # the groups of one cell no longer add up to "Ausland", one dwelling has no building
        cells.loc[1, _catalog("100m")["Geburtsland"][0][2]] += 3
        total = _catalog("100m")["Geb_Gebaeudetyp"][1] + "_adj"
        cells.loc[2, total] = 0.0
    return cells, parents


def _attrs(cells, parents, active=TOPICS):
    cells.attrs["active_topics"] = list(active)
    parents.attrs["active_topics"] = list(active)
    cells.attrs["complete_parent_ids"] = tuple(parents["GITTER_ID_1km"][:-1])
    return cells, parents


@pytest.mark.parametrize("squares_per_block", [1, 2, 1000])
def test_blocks_give_the_same_result_as_one_audit(squares_per_block):
    cells, parents = _attrs(*_two_levels())
    whole = consistency.audit(cells, parents, stage="candidate").drop(columns=LISTS)
    blocks = consistency.summarize(cells, parents, squares_per_block=squares_per_block)
    assert (blocks["violations"].fillna(0) > 0).any()
    assert list(blocks.columns) == list(whole.columns)
    for column in whole.columns:
        if column == "absolute_sum":
            np.testing.assert_allclose(blocks[column].astype(float), whole[column].astype(float),
                                       atol=1e-6, equal_nan=True)
        elif column in ("coverage", "violations", "at_least_one", "maximum"):
            np.testing.assert_allclose(blocks[column].astype(float), whole[column].astype(float),
                                       equal_nan=True)
        else:
            assert blocks[column].tolist() == whole[column].tolist(), column


def test_summarize_leaves_the_inputs_alone():
    cells, parents = _attrs(*_two_levels())
    before = cells.copy()
    consistency.summarize(cells, parents, squares_per_block=2)
    pd.testing.assert_frame_equal(cells, before)
    assert cells.attrs["active_topics"] == parents.attrs["active_topics"] == list(TOPICS)
    assert cells.attrs["complete_parent_ids"] == ("S0", "S1", "S2", "S3")


class _CountedIds(tuple):
    """pandas deep-copies ``attrs`` on every column access; this list of ids counts the copies."""
    copies = 0

    def __deepcopy__(self, memo):
        _CountedIds.copies += 1
        return self


def test_the_ids_are_not_copied_per_column_or_block(monkeypatch):
    """With the 212,000 squares of the country one report took 45 minutes, mostly for these copies."""
    copies = []
    for squares_per_block in (1000, 1):
        cells, parents = _attrs(*_two_levels())
        cells.attrs["complete_parent_ids"] = _CountedIds(cells.attrs["complete_parent_ids"])
        monkeypatch.setattr(_CountedIds, "copies", 0)
        consistency.summarize(cells, parents, squares_per_block=squares_per_block)
        copies.append(_CountedIds.copies)
        monkeypatch.setattr(_CountedIds, "copies", 0)
        consistency.audit(cells, parents, stage="candidate")
        copies.append(_CountedIds.copies)
    assert max(copies) <= 5


def test_undeclared_square_and_cells_without_a_square_in_blocks():
    """S4 is not declared complete, two cells have no known square: neither enters the sums."""
    cells, parents = _attrs(*_two_levels(broken=False))
    parents.loc[4, _catalog("1km")["Geburtsland"][1] + "_adj"] += 7  # S4: would be a deviation
    result = consistency.summarize(cells, parents, squares_per_block=2).set_index(["level", "topic", "rule"])
    between = result.loc[("1km", "Geburtsland", "child_total")]
    # S0, S1 and S3; S2 has no cells
    assert (between["status"], between["checked"], between["missing"]) == ("pass", 3, 2)
    assert result.loc[("100m", "Geburtsland", "row_total"), "checked"] == len(cells)
    assert result.loc[("1km", "Geburtsland", "row_total"), "violations"] == 1


SUBSET = '[scope]\nmode = "subset"\nars_prefixes = ["03101"]'


def _config(tmp_path, extra="", run="", harmonize=""):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "c.toml").write_text(
        '[data]\ninputs_dir = "in"\noutputs_dir = "out"\nversion_tag = "t"\n'
        f'[harmonize]\ntopics = ["Geb_Gebaeudetyp"]\n{harmonize}\n[run]\n{run}\n{extra}\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.inputs_dir.mkdir(exist_ok=True)
    cfg.outputs_dir.mkdir(exist_ok=True)
    return cfg


def _write_outputs(cfg, *, keep=None, subset=False):
    cells, parents = _two_levels(orphans=0)
    if keep is not None:
        cells = cells[[c for c in cells.columns if keep(c)]]
        parents = parents[[c for c in parents.columns if keep(c)]]
    path = cfg.out_100
    if subset:  # the extend stage writes no 100 m id into the subset file
        path = path.with_name(path.stem + "_SUBSET.parquet")
        cells = cells.drop(columns="GITTER_ID_100m")
    cells.to_parquet(path, index=False)
    parents.to_parquet(cfg.out_1, index=False)


def test_report_separates_guaranteed_rules(tmp_path, caplog, monkeypatch):
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    cfg = _config(tmp_path)
    _write_outputs(cfg)
    with caplog.at_level("INFO", logger="cleancensus"):
        consistency.report_consistency(cfg)
    report = pd.read_csv(cfg.outputs_dir / "consistency_t.csv")
    assert list(report.columns) == REPORT_COLUMNS
    keyed = report.set_index(["level", "topic", "rule"])
    assert keyed.loc[("100m", "Geburtsland", "foreign_subgroups"), "guaranteed"]
    assert keyed.loc[("100m", "Geburtsland", "foreign_subgroups"), "status"] == "fail"
    assert keyed.loc[("100m", "Geburtsland", "foreign_subgroups"), "violations"] == 1
    dwellings = report[report["rule"].str.startswith("dwellings_without_buildings")]
    assert len(dwellings) and not dwellings["guaranteed"].any()
    assert (dwellings["status"] == "fail").any()
    assert set(report["status"]) <= {"pass", "fail", "error"}
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len([w for w in warnings if "Geburtsland" in w and "100m" in w]) == 1
    assert not [w for w in warnings if "Whg_Gebaeudetyp" in w or "dwellings" in w]
    info = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert any("consistency_t.csv" in m for m in info)


GROUP_RULES = ("singles", "single_parents", "couples", "multi_person_without_nuclear_family")


@pytest.mark.parametrize("shared", [True, False])
def test_shared_household_groups_are_guaranteed_only_with_the_switch(tmp_path, shared):
    cfg = _config(tmp_path, harmonize=f"shared_household_groups = {str(shared).lower()}")
    _write_outputs(cfg)
    for level, path in (("100m", cfg.out_100), ("1km", cfg.out_1)):
        frame = pd.read_parquet(path)
        for topic, values in (("Haushaltsgroesse", (3, 0, 4, 0, 0, 0)), ("Lebensform", (3, 4, 0, 0, 0, 0, 0)),
                              ("HH_Familientyp", (3, 0, 4, 0, 0))):
            _fill(frame, level, topic, [float(v) for v in values], float(sum(values)))
        frame.to_parquet(path, index=False)
    consistency.report_consistency(cfg)
    report = pd.read_csv(cfg.outputs_dir / "consistency_t.csv")
    groups = report[report["rule"].isin(GROUP_RULES)]
    assert set(groups["rule"]) == set(GROUP_RULES) and (groups["guaranteed"] == shared).all()
    others = report[report["rule"].isin(["households", "couples_with_children_vs_size"])]
    assert len(others) and not others["guaranteed"].any()


def test_findings_never_fail_a_run(tmp_path):
    on = _config(tmp_path / "on")
    off = _config(tmp_path / "off", run="consistency_report = false")
    for cfg in (on, off):
        _write_sanity_inputs(cfg)
    assert run_sanity(on) == run_sanity(off)
    assert (on.outputs_dir / "consistency_t.csv").exists()


def test_a_crash_of_the_report_does_not_end_the_run(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    off = _config(tmp_path / "off", run="consistency_report = false")
    on = _config(tmp_path / "on")
    for cfg in (on, off):
        _write_sanity_inputs(cfg)
    old = on.outputs_dir / "consistency_t.csv"
    old.write_text("report of an earlier run")

    def crash(*args, **kwargs):
        raise MemoryError("no room for the blocks")
    monkeypatch.setattr(consistency, "summarize", crash)
    with caplog.at_level("INFO", logger="cleancensus"):
        assert run_sanity(on) == run_sanity(off)
    (warning,) = [r.getMessage() for r in caplog.records if "no room for the blocks" in r.getMessage()]
    assert "MemoryError" in warning and "cell files are complete" in warning
    assert not old.exists()  # it describes other files


def test_an_interrupted_write_leaves_no_half_report(tmp_path, monkeypatch):
    cfg = _config(tmp_path)
    _write_sanity_inputs(cfg)
    real = pd.DataFrame.to_csv

    def break_off(self, path, **kwargs):
        real(self.head(1), path, **kwargs)
        raise OSError("disk full")
    monkeypatch.setattr(pd.DataFrame, "to_csv", break_off)
    before = set(cfg.outputs_dir.iterdir())
    with pytest.raises(OSError, match="disk full"):
        consistency.report_consistency(cfg)
    assert set(cfg.outputs_dir.iterdir()) == before


def test_an_old_report_that_cannot_be_deleted_is_named(tmp_path, monkeypatch, caplog):
    """On Windows another program that has the file open keeps it from being replaced."""
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    cfg = _config(tmp_path)
    _write_sanity_inputs(cfg)
    old = cfg.outputs_dir / "consistency_t.csv"
    old.write_text("report of an earlier run")
    unlink = type(old).unlink

    def locked(self, *args, **kwargs):
        if self == old:
            raise PermissionError(13, "used by another process")
        unlink(self, *args, **kwargs)
    monkeypatch.setattr(type(old), "unlink", locked)
    with caplog.at_level("WARNING", logger="cleancensus"):
        run_sanity(cfg)
    (warning,) = [r.getMessage() for r in caplog.records if "consistency_t.csv" in r.getMessage()]
    assert "earlier run" in warning and "close" in warning and "--from sanity" in warning
    assert old.read_text() == "report of an earlier run"


def _write_sanity_inputs(cfg):
    """Output files that run_sanity can read, with a broken birth hierarchy."""
    _write_outputs(cfg)
    cells = pd.read_parquet(cfg.out_100)
    for col in (pl.POP, pl.HH_RAW, pl.HH_ADJ, *pl.SIZE_COLS):
        cells[col] = 1.0
    cells.to_parquet(cfg.out_100, index=False)
    cells.to_parquet(cfg.resolved_path_100, index=False)
    cells.to_parquet(cfg.path_100, index=False)
    total = _catalog("10km")["Geb_Gebaeudetyp"][1]
    pd.DataFrame({total: [float(cells[_catalog("100m")["Geb_Gebaeudetyp"][1] + "_adj"].sum())]}).to_parquet(
        cfg.path_10, index=False)


def test_switch_off_writes_no_file(tmp_path):
    cfg = _config(tmp_path, run="consistency_report = false")
    assert cfg.consistency_report is False
    _write_sanity_inputs(cfg)
    run_sanity(cfg)
    assert not list(cfg.outputs_dir.glob("consistency_*"))


def test_subset_file_without_ages(tmp_path):
    cfg = _config(tmp_path, extra=SUBSET)
    _write_outputs(cfg, subset=True)
    consistency.report_consistency(cfg)
    report = pd.read_csv(cfg.outputs_dir / "consistency_t_SUBSET.csv")
    assert not report["topic"].isin(["Alter", "Geschlecht"]).any()
    assert "Geburtsland" in set(report["topic"])
    assert not (cfg.outputs_dir / "consistency_t.csv").exists()


def test_subset_compares_only_the_squares_of_the_subset(tmp_path):
    cfg = _config(tmp_path, extra=SUBSET)
    cells, parents = _two_levels(orphans=0)
    cells = cells[cells["GITTER_ID_1km"].isin(["S0", "S1"])]
    cells.drop(columns="GITTER_ID_100m").to_parquet(
        cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet"), index=False)
    parents.to_parquet(cfg.out_1, index=False)
    consistency.report_consistency(cfg)
    report = pd.read_csv(cfg.outputs_dir / "consistency_t_SUBSET.csv")
    row = report[(report["level"] == "1km") & (report["topic"] == "Geburtsland")
                 & (report["rule"] == "row_total")].iloc[0]
    assert row["checked"] == 2


def test_the_report_reads_every_column_a_rule_uses(tmp_path):
    """The file has ages, populations and unrelated columns; reading only some changes nothing."""
    cfg = _config(tmp_path)
    cells, parents = _two_levels(orphans=0)
    extra = {f"POP_TOTAL_{{}}_adj": 4.0, "M_TOTAL": 2.02, "F_TOTAL": 3.03, "unrelated": "x"}
    for age in consistency.age_cols():
        extra.update({age: 0.04, f"M_{age}": 0.02, f"F_{age}": 0.03})  # the sexes do not add up
    cells = cells.assign(**{k.format("100m"): v for k, v in extra.items()})
    parents = parents.assign(**{k.format("1km"): v for k, v in extra.items()})
    cells.to_parquet(cfg.out_100, index=False)
    parents.to_parquet(cfg.out_1, index=False)
    consistency.report_consistency(cfg)
    report = pd.read_csv(cfg.outputs_dir / "consistency_t.csv")

    cells.attrs["active_topics"] = parents.attrs["active_topics"] = list(TOPICS)
    cells.attrs["complete_parent_ids"] = tuple(parents["GITTER_ID_1km"])
    whole = consistency.audit(cells, parents, stage="candidate")
    whole = whole[~whole["status"].isin(["inactive", "unavailable"])]
    ages = report[report["topic"].isin(["Alter", "Geschlecht"])]
    assert len(ages) and (ages["status"] == "fail").any() and ages["guaranteed"].all()
    assert len(report) == len(whole)
    assert report["status"].tolist() == whole["status"].tolist()
    assert report["checked"].tolist() == whole["checked"].tolist()
