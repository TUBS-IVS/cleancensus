import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from cleancensus.config import load_config
from cleancensus import stages
from tests.test_dwelling_type_weight import run_extend
from tests.test_plausibility import CELLS, SUBSET, _frame, _run_extend


def _cfg(tmp_path, body=""):
    p = tmp_path / "config.toml"
    p.write_text(body, encoding="utf-8")
    return load_config(p)


def test_downscale_kw_matches_reference(tmp_path):
    assert stages.DOWNSCALE_KW == dict(inner_passes=10, outer_iters=2, rake_tol=1e-11,
                                       rake_max_iter=1000, validate_row_tol=2e-4, verbose=False)


def test_build_subset_parents_national_is_none(tmp_path):
    cfg = _cfg(tmp_path)
    assert stages.build_subset_parents(cfg) is None


def test_stage_a_aborts_on_no_specs(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    monkeypatch.setattr("cleancensus.stages.build_new_topic_specs", lambda *a, **k: [])
    with pytest.raises(SystemExit):
        stages.run_stage_a(cfg)


def test_only_the_fit_key_tells_a_file_from_a_plain_one(tmp_path):
    """Values, columns, types, row groups and compression are those of ``DataFrame.to_parquet``."""
    n = 1_100_000  # more than one row group
    frame = pd.DataFrame({"a": np.arange(n, dtype="float32"), "id": ["x", None] * (n // 2), "b": True})
    frame.to_parquet(tmp_path / "plain.parquet", index=False)
    stages.write_frame(frame, tmp_path / "fit.parquet", {"s": True})
    plain, fit = (pq.ParquetFile(tmp_path / f"{name}.parquet") for name in ("plain", "fit"))
    assert fit.read().equals(plain.read()) and plain.metadata.num_row_groups == 2
    for g in range(2):
        for c in range(3):
            a, b = (f.metadata.row_group(g).column(c).to_dict() for f in (plain, fit))
            for key in ("file_offset", "data_page_offset", "dictionary_page_offset"):
                a.pop(key), b.pop(key)
            assert a == b
    metadata = dict(fit.schema_arrow.metadata)
    assert metadata.pop(b"cleancensus_fit") == b'{"s": true}'
    assert metadata == plain.schema_arrow.metadata
    assert stages.read_fit(tmp_path / "fit.parquet") == {"s": True}
    assert stages.read_fit(tmp_path / "plain.parquet") == {}


@pytest.mark.parametrize("types", ["true", "false"])
@pytest.mark.parametrize("switch", ["true", "false"])
def test_both_extend_stages_store_their_settings(tmp_path, switch, types):
    run_extend(tmp_path / "x", switch, f"building_types_from_dwellings = {types}\n")
    cfg = load_config(tmp_path / "x/c.toml")
    # null: the fit of prepared ages is not known
    expected = {"two_level_topics": True, "full_weight_dwelling_types": switch == "true",
                "building_types_from_dwellings": types == "true", "fine_age_groups": None,
                "fill_hidden_cells": True, "shared_household_groups": True, "topics": sorted(cfg.topics)}
    # residents_outside_households exists at 100 m only; null at 1 km: the config asks nothing there
    for level, path, own in (("1km", cfg.out_1, {"residents_outside_households": None}),
                             ("100m", cfg.out_100, {"residents_outside_households": True, "ars_prefixes": []})):
        assert stages.extend_fit(cfg, level) == stages.read_fit(path) == {**expected, **own}


@pytest.mark.parametrize("fine", [True, False])
def test_the_switch_of_the_ages_is_stored_if_the_ages_come_from_work_files(tmp_path, fine):
    """Also if the stage ``ages`` itself is off and its files are cached."""
    run_extend(tmp_path / "x", "true")
    text = (tmp_path / "x/c.toml").read_text(encoding="utf-8")
    (tmp_path / "x/c.toml").write_text(f"{text}fine_age_groups = {str(fine).lower()}\n[stages]\ntopics8 = true\n"
                                       "regiostar = true\n", encoding="utf-8")
    cfg = load_config(tmp_path / "x/c.toml")
    cfg.work_dir.mkdir()
    for prepared, work in ((cfg.path_1, cfg.resolved_path_1), (cfg.path_100, cfg.resolved_path_100)):
        prepared.rename(work)
    stages.run_stage_a(cfg)
    stages.run_stage_b(cfg)
    for path in (cfg.out_1, cfg.out_100):
        assert stages.read_fit(path)["fine_age_groups"] is fine


def test_subset_file_stores_its_settings(tmp_path, monkeypatch):
    cfg, _ = _run_extend(tmp_path, monkeypatch, _frame(CELLS).assign(Kreis=1), SUBSET)
    fit = stages.read_fit(cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet"))
    assert fit == stages.extend_fit(cfg, "100m") and fit["ars_prefixes"] == sorted(cfg.ars_prefixes) != []
