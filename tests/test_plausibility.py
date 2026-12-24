"""Tests for cleancensus/plausibility.py: unpublished household counts, persons vs. sizes."""
import json
import logging

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from cleancensus import names
from cleancensus import plausibility as pl
from cleancensus.config import PRODUCER_STAGES, load_config


def _frame(rows):
    """rows: id -> (persons, published households, households by size 1..6+)."""
    out = []
    for cell, (persons, published, sizes) in rows.items():
        out.append({"GITTER_ID_100m": cell, "GITTER_ID_1km": "A", pl.POP: persons,
                    pl.HH_RAW: published, pl.HH_ADJ: float(sum(sizes)),
                    **dict(zip(pl.SIZE_COLS, map(float, sizes)))})
    return pd.DataFrame(out)


CELLS = {
    "fits": (10.0, 5.0, (2, 2, 0, 1, 0, 0)),
    "too few persons": (4.0, 5.0, (2, 2, 0, 1, 0, 0)),
    "too many persons": (15.0, 5.0, (2, 2, 0, 1, 0, 0)),
    "too many, trace of 6+": (15.0, 5.0, (2, 2, 0, 1, 0, 1e-3)),
    "open class": (15.0, 5.0, (2, 2, 0, 0, 0, 1)),
    "unpublished": (4.0, np.nan, (0, 0, 0, 0, 0, 0)),
    "unpublished as 0": (4.0, 0.0, (0, 0, 0, 0, 0, 0)),
    "empty": (0.0, np.nan, (0, 0, 0, 0, 0, 0)),
}


def test_unpublished_counts_differ_from_true_zeros():
    df = _frame(CELLS)
    flagged = df.loc[pl.household_count_unpublished(df), "GITTER_ID_100m"]
    assert list(flagged) == ["unpublished", "unpublished as 0"]


def test_conflicts_name_the_cells_and_the_size_of_the_contradiction():
    found = pl.person_household_conflicts(_frame(CELLS)).set_index("GITTER_ID_100m")
    assert list(found.index) == ["too few persons", "too many persons",
                                 "too many, trace of 6+"]
    assert found.loc["too few persons", "missing_persons"] == 6
    assert found.loc["too many persons", "surplus_persons"] == 5


def test_a_published_count_that_the_scaling_sets_to_0_is_reported():
    """The 1 km square has no published count, so the harmonized count of its cells is 0."""
    df = _frame({"scaled to 0": (8.0, 4.0, (0, 0, 0, 0, 0, 0))})
    assert not pl.household_count_unpublished(df).any()
    found = pl.person_household_conflicts(df)
    assert found[["households_published", "households", "surplus_persons"]].iloc[0].tolist() == [4, 0, 8]


def test_report_writes_the_cells_without_failing_the_run(tmp_path):
    (tmp_path / "c.toml").write_text(
        '[data]\ninputs_dir = "in"\noutputs_dir = "out"\nversion_tag = "t"\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.inputs_dir.mkdir()
    cfg.outputs_dir.mkdir()
    _frame(CELLS).to_parquet(cfg.out_100, index=False)
    pl.report_person_household_conflicts(cfg)
    written = pd.read_parquet(cfg.outputs_dir / "person_household_conflicts_t.parquet")
    assert len(written) == 3


def test_interrupted_report_keeps_the_former_one(tmp_path, monkeypatch):
    (tmp_path / "c.toml").write_text('[data]\noutputs_dir = "out"\nversion_tag = "t"\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.outputs_dir.mkdir()
    _frame(CELLS).to_parquet(cfg.out_100, index=False)
    path = cfg.outputs_dir / "person_household_conflicts_t.parquet"
    path.write_text("former")

    def break_off(self, *args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(pq.ParquetWriter, "write_table", break_off)
    with pytest.raises(OSError, match="disk full"):
        pl.report_person_household_conflicts(cfg)
    assert path.read_text() == "former"
    assert set(cfg.outputs_dir.iterdir()) == {path, cfg.out_100}


def _run_extend(tmp_path, monkeypatch, cells, scope):
    """run_stage_b with one topic on the given cells; returns the config and the output."""
    from cleancensus.stages import run_stage_b
    from cleancensus.topics import build_new_topic_specs

    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    parent = build_new_topic_specs("1km", names=["HH_Seniorenstatus"])[0]
    child = build_new_topic_specs("100m", names=["HH_Seniorenstatus"])[0]
    cells = cells.assign(is_orphan=False, Land=3, Regierungsbezirk=1,
                         **{"Einwohner_Bevoelkerungszahl_100m-Gitter": cells[pl.POP]})
    cells["DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter"] = 0.0
    cells[child.child_row_total_col] = cells[pl.HH_ADJ]
    cells[child.child_cat_cols] = 0.0
    cells[child.child_cat_cols[0]] = cells[pl.HH_ADJ]
    total = cells.groupby("GITTER_ID_1km")[pl.HH_ADJ].sum()
    squares = pd.DataFrame({"GITTER_ID_1km": total.index})
    squares[child.parent_cat_cols] = 0.0
    for column in (child.parent_cat_cols[0], parent.child_row_total_col,
                   parent.child_row_total_col + "_adj"):
        squares[column] = total.to_numpy()
    (tmp_path / "c.toml").write_text(
        '[data]\ninputs_dir = "in"\noutputs_dir = "out"\nversion_tag = "t"\n'
        '[harmonize]\ntopics = ["HH_Seniorenstatus"]\nderived_tenure = false\nderived_vacancy = false\n'
        f'[scope]\n{scope}\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.inputs_dir.mkdir()
    cfg.outputs_dir.mkdir()
    cells.to_parquet(cfg.path_100, index=False)
    squares.to_parquet(cfg.out_1, index=False)
    run_stage_b(cfg)
    path = cfg.out_100
    if cfg.mode == "subset":
        path = path.with_name(path.stem + "_SUBSET.parquet")
    return cfg, pd.read_parquet(path)


SUBSET = 'mode = "subset"\nars_prefixes = ["03101"]'


@pytest.mark.parametrize("scope", ['mode = "national"', SUBSET])
def test_extend_output_carries_the_flag(tmp_path, monkeypatch, scope):
    _, out = _run_extend(tmp_path, monkeypatch, _frame(CELLS).assign(Kreis=1), scope)
    assert out[pl.UNPUBLISHED].dtype == bool
    assert out[pl.UNPUBLISHED].sum() == 2


def test_flag_follows_the_published_count_where_the_whole_square_is_unpublished():
    """There the harmonized count is an equal share of the square, not 0."""
    df = _frame({"share of the square": (4.0, np.nan, (1, 1, 0, 0, 0, 0))})
    assert df[pl.HH_ADJ].item() == 2
    assert pl.household_count_unpublished(df).all()


def test_subset_run_reports_only_its_own_cells(tmp_path, monkeypatch, caplog):
    """From extend to sanity, with contradicting and unpublished cells outside of the subset."""
    from cleancensus.sanity import run_sanity

    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    inside = _frame(CELLS).assign(Kreis=1)
    outside = _frame(CELLS).assign(Kreis=2, GITTER_ID_1km="B")
    outside["GITTER_ID_100m"] += " B"
    with caplog.at_level("INFO", logger="cleancensus"):
        cfg, _ = _run_extend(tmp_path, monkeypatch, pd.concat([inside, outside]), SUBSET)
    assert "no published household count: 2 (8 persons)" in caplog.text
    assert run_sanity(cfg) == 0
    written = pd.read_parquet(cfg.outputs_dir / "person_household_conflicts_t_SUBSET.parquet")
    assert set(written["GITTER_ID_1km"]) == {"A"}
    assert len(written) == 3


def test_national_output_carries_the_columns_of_the_report(tmp_path, monkeypatch):
    """The report is the same as from the input of the extend stage."""
    cfg, _ = _run_extend(tmp_path, monkeypatch, _frame(CELLS).assign(Kreis=1), 'mode = "national"')
    pl.report_person_household_conflicts(cfg)
    written = pd.read_parquet(cfg.outputs_dir / "person_household_conflicts_t.parquet")
    expected = pl.person_household_conflicts(pd.read_parquet(cfg.path_100).fillna(0))
    pd.testing.assert_frame_equal(written, expected.reset_index(drop=True))


@pytest.mark.parametrize("scope", ['mode = "national"', SUBSET])
def test_report_of_one_tag_never_takes_the_values_of_another(tmp_path, monkeypatch, caplog, scope):
    """Both tags share the work files; the check of A runs after B has rebuilt them."""
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)

    def config(tag, noise_sd):
        (tmp_path / f"{tag}.toml").write_text(
            f'[data]\nversion_tag = "{tag}"\n[denoise]\nenabled = true\nnoise_sd = {noise_sd}\n'
            f"[scope]\n{scope}\n[stages]\n" + "".join(f"{s} = true\n" for s in PRODUCER_STAGES),
            encoding="utf-8")
        return load_config(tmp_path / f"{tag}.toml")

    def finish(cfg, cells):
        for folder in (cfg.work_dir, cfg.outputs_dir):
            folder.mkdir(parents=True, exist_ok=True)
        for name in ("09_denoise_100m.parquet", "09_denoise_model.npz"):
            (cfg.work_dir / name).touch()
        (cfg.work_dir / "09_denoise_report.json").write_text(
            json.dumps({"parameters": cfg.denoise.parameters()}), encoding="utf-8")
        cells = _frame(cells)
        cells.to_parquet(cfg.resolved_path_100, index=False)
        cells.to_parquet(cfg.out_100, index=False)
        cells[["GITTER_ID_1km"]].to_parquet(
            cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet"), index=False)
        pl.report_person_household_conflicts(cfg)
        return cfg.outputs_dir / names.conflicts(cfg.version_tag, subset=cfg.mode == "subset")

    a, b = config("a_dn", 1.385), config("b_dn", 2.5)
    report = finish(a, CELLS)
    before = report.read_bytes()
    assert len(pd.read_parquet(report)) == 3
    assert len(pd.read_parquet(finish(b, {"fits": CELLS["fits"]}))) == 0
    assert "noise_sd" not in caplog.text
    pl.report_person_household_conflicts(a)
    assert report.read_bytes() == before
    assert ("noise_sd 2.5 -> 1.385" in caplog.text) == (a.mode == "subset")


def test_manifest_lists_the_conflict_report(tmp_path, monkeypatch):
    """The manifest names every output file of a run, the report of the sanity stage included."""
    from cleancensus import cli

    (tmp_path / "config.toml").write_text(
        '[data]\ninputs_dir = "in"\noutputs_dir = "out"\nversion_tag = "t"\n', encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    (out / "person_household_conflicts_t.parquet").write_bytes(b"x")
    monkeypatch.setattr(cli, "run_pipeline", lambda *args, **kwargs: ({}, 0))
    monkeypatch.setattr("sys.argv", ["cleancensus", "--config", str(tmp_path / "config.toml")])
    assert cli.main() == 0
    manifest = json.loads((out / "run_manifest_t.json").read_text(encoding="utf-8"))
    assert "person_household_conflicts_t.parquet" in manifest["outputs"]
