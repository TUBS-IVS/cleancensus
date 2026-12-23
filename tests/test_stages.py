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


@pytest.mark.parametrize("switch", ["true", "false"])
def test_both_extend_stages_store_their_settings(tmp_path, switch):
    run_extend(tmp_path / "x", switch)
    cfg = load_config(tmp_path / "x/c.toml")
    expected = {"two_level_topics": True, "full_weight_dwelling_types": switch == "true"}
    assert stages.extend_fit(cfg) == stages.read_fit(cfg.out_1) == stages.read_fit(cfg.out_100) == expected


@pytest.mark.parametrize("fine", ["true", "false"])
def test_the_switch_of_the_ages_is_stored_only_if_the_ages_are_computed(tmp_path, fine):
    def fit(ages):
        return stages.extend_fit(_cfg(
            tmp_path, f"[harmonize]\nfine_age_groups = {fine}\n[stages]\nages = {ages}\n"))

    assert "fine_age_groups" not in fit("false")
    assert fit("true") == {**fit("false"), "fine_age_groups": fine == "true"}


def test_subset_file_stores_its_settings(tmp_path, monkeypatch):
    cfg, _ = _run_extend(tmp_path, monkeypatch, _frame(CELLS).assign(Kreis=1), SUBSET)
    assert stages.read_fit(cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")) == stages.extend_fit(cfg)
