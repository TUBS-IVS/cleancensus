"""Unit tests for cleancensus.z22 (no network access required)."""
from __future__ import annotations

import io
from types import SimpleNamespace

import pandas as pd
import pytest


# ---------------------------------------------------------------------------
# GITTER_ID formula tests (hardcoded from verified real examples)
# ---------------------------------------------------------------------------

class TestGitterIdFormula:
    """Verified against T:\\petre\\UCFL\\...\\merged_*_gitter.csv."""

    def test_10km_known_cell(self):
        """x_mp=4335000, y_mp=2685000 -> CRS3035RES10000mN2680000E4330000."""
        from cleancensus.z22 import make_gitter_id
        assert make_gitter_id(4335000, 2685000, "10km") == "CRS3035RES10000mN2680000E4330000"

    def test_10km_second_known_cell(self):
        from cleancensus.z22 import make_gitter_id
        assert make_gitter_id(4345000, 2695000, "10km") == "CRS3035RES10000mN2690000E4340000"

    def test_1km_known_cell(self):
        """x_mp=4337500, y_mp=2689500 -> CRS3035RES1000mN2689000E4337000."""
        from cleancensus.z22 import make_gitter_id
        assert make_gitter_id(4337500, 2689500, "1km") == "CRS3035RES1000mN2689000E4337000"

    def test_100m_known_cell(self):
        """x_mp=4337050, y_mp=2689150 -> CRS3035RES100mN2689100E4337000."""
        from cleancensus.z22 import make_gitter_id
        assert make_gitter_id(4337050, 2689150, "100m") == "CRS3035RES100mN2689100E4337000"

    def test_10km_half_cell_is_5000(self):
        from cleancensus.z22 import make_gitter_id, _LEVEL_HALF
        assert _LEVEL_HALF["10km"] == 5000

    def test_1km_half_cell_is_500(self):
        from cleancensus.z22 import _LEVEL_HALF
        assert _LEVEL_HALF["1km"] == 500

    def test_100m_half_cell_is_50(self):
        from cleancensus.z22 import _LEVEL_HALF
        assert _LEVEL_HALF["100m"] == 50

    def test_res_strings(self):
        from cleancensus.z22 import _LEVEL_RES_STR
        assert _LEVEL_RES_STR["10km"] == "10000m"
        assert _LEVEL_RES_STR["1km"] == "1000m"
        assert _LEVEL_RES_STR["100m"] == "100m"


# ---------------------------------------------------------------------------
# FEATURE_MAP shape tests
# ---------------------------------------------------------------------------

class TestFeatureMapShape:
    def test_feature_map_imported(self):
        from cleancensus.z22 import FEATURE_MAP
        assert isinstance(FEATURE_MAP, dict)

    def test_all_keys_are_2_tuples_of_str_int(self):
        from cleancensus.z22 import FEATURE_MAP
        for key in FEATURE_MAP:
            assert isinstance(key, tuple) and len(key) == 2, f"Bad key: {key}"
            feat, cat = key
            assert isinstance(feat, str) and len(feat) > 0, f"Bad feature in key: {key}"
            assert isinstance(cat, int), f"Category code must be int, got {type(cat)} in key: {key}"

    def test_values_are_non_empty_strings(self):
        from cleancensus.z22 import FEATURE_MAP
        for key, val in FEATURE_MAP.items():
            assert isinstance(val, str) and len(val) > 0, f"Empty/non-string value for key {key}"

    def test_values_are_unique(self):
        from cleancensus.z22 import FEATURE_MAP
        values = list(FEATURE_MAP.values())
        duplicates = [v for v in values if values.count(v) > 1]
        assert not duplicates, f"Duplicate column base names in FEATURE_MAP: {set(duplicates)}"

    def test_no_level_suffix_in_values(self):
        """Values should NOT contain the level suffix (that is added at merge time)."""
        from cleancensus.z22 import FEATURE_MAP
        for key, val in FEATURE_MAP.items():
            for level in ("_10km-Gitter", "_1km-Gitter", "_100m-Gitter"):
                assert level not in val, f"Value for {key} contains level suffix: {val!r}"

    def test_minimum_size(self):
        from cleancensus.z22 import FEATURE_MAP
        # Verified complete: all 36 z22data features fully mapped = 160 entries
        # (spot-gated 2026-06-11; see docs/Z22_GATE_REPORT.md "Coverage completion")
        assert len(FEATURE_MAP) >= 160, f"FEATURE_MAP too small: {len(FEATURE_MAP)} entries (expected >= 160)"

    def test_all_36_z22data_features_present(self):
        """All 36 z22data 100m feature names must have at least one FEATURE_MAP entry."""
        from cleancensus.z22 import FEATURE_MAP
        required = {
            "age_avg", "age_from_65", "age_long", "age_short", "age_under_18",
            "birth_country", "building_constr_year", "building_dwellings",
            "building_heat_src", "building_heat_type", "building_size", "buildings",
            "citizens", "citizenship", "citizenship_group", "dwelling_building_size",
            "dwelling_heat_src", "dwelling_heat_type", "dwelling_rooms", "dwelling_space",
            "dwellings", "families", "family_type", "floor_space", "foreigners",
            "foreigners_from_18", "household_size_avg", "household_size_group",
            "households", "inhabitant_space", "marital_status", "market_vacancies",
            "owner_occupier", "population", "rent_avg", "vacancies",
        }
        mapped = {feat for feat, _cat in FEATURE_MAP}
        missing = required - mapped
        assert not missing, f"Features missing from FEATURE_MAP: {sorted(missing)}"

    def test_vacancies_features_present(self):
        """vacancies and market_vacancies (Leerstand) must be mapped (no T: counterpart)."""
        from cleancensus.z22 import FEATURE_MAP
        assert ("vacancies", 0) in FEATURE_MAP, "vacancies_0 missing"
        assert ("market_vacancies", 0) in FEATURE_MAP, "market_vacancies_0 missing"
        assert ("owner_occupier", 0) in FEATURE_MAP, "owner_occupier_0 missing"

    def test_population_key_present(self):
        from cleancensus.z22 import FEATURE_MAP
        assert ("population", 0) in FEATURE_MAP

    def test_marital_status_all_8_categories(self):
        from cleancensus.z22 import FEATURE_MAP
        for cat in range(1, 9):
            assert ("marital_status", cat) in FEATURE_MAP, f"marital_status_{cat} missing"

    def test_age_long_all_9_categories(self):
        from cleancensus.z22 import FEATURE_MAP
        for cat in range(1, 10):
            assert ("age_long", cat) in FEATURE_MAP, f"age_long_{cat} missing"

    def test_age_short_all_5_categories(self):
        from cleancensus.z22 import FEATURE_MAP
        for cat in range(1, 6):
            assert ("age_short", cat) in FEATURE_MAP, f"age_short_{cat} missing"


# ---------------------------------------------------------------------------
# Pipeline registry test
# ---------------------------------------------------------------------------

class TestMergeStageInRegistry:
    def test_merge_stage_present(self):
        from cleancensus.pipeline import REGISTRY
        names = [s.name for s in REGISTRY]
        assert "merge" in names

    def test_merge_stage_implemented(self):
        from cleancensus.pipeline import REGISTRY
        merge_stage = next(s for s in REGISTRY if s.name == "merge")
        assert merge_stage.implemented, "merge stage must be implemented=True"

    def test_merge_stage_has_run_callable(self):
        from cleancensus.pipeline import REGISTRY
        merge_stage = next(s for s in REGISTRY if s.name == "merge")
        assert callable(merge_stage.run), "merge stage must have a callable run"

    def test_merge_stage_has_is_complete_callable(self):
        from cleancensus.pipeline import REGISTRY
        merge_stage = next(s for s in REGISTRY if s.name == "merge")
        assert callable(merge_stage.is_complete), "merge stage must have callable is_complete"

    def test_merge_is_first_stage(self):
        from cleancensus.pipeline import REGISTRY, STAGE_NAMES
        assert STAGE_NAMES[0] == "merge"

    def test_merge_disabled_by_default(self, tmp_path):
        """merge should show skip-disabled in the dry-run plan when not enabled."""
        from cleancensus.config import Config
        from cleancensus.pipeline import plan

        cfg = Config(
            inputs_dir=tmp_path / "inputs",
            outputs_dir=tmp_path / "outputs",
            version_tag="test",
            topics=["Whg_Gebaeudetyp"],
            derived_tenure=False,
            derived_vacancy=False,
            mode="national",
            ars_prefixes=[],
            sanity="skip",
            write_manifest=False,
            stages={s: False for s in ("merge", "totals", "ages", "gemeinde", "gender",
                                        "topics8", "aggs", "regiostar", "extend")},
            config_path=tmp_path / "config.toml",
        )
        steps = plan(cfg)
        merge_step = next(s for s in steps if s["name"] == "merge")
        assert merge_step["action"] == "skip-disabled"


# ---------------------------------------------------------------------------
# Semantic direction of the building/dwelling Gebaeudetyp mapping
# ---------------------------------------------------------------------------

class TestGebaeudetypSemanticDirection:
    """Guard the SEMANTICALLY CORRECT mapping direction.

    z22data's feature names were swapped relative to their contents (z22data
    issue #4, reported by us); the MFH_13+ discriminator pins the ground truth:
      'building_size' cat 9 (MFH 13+) -> BUILDINGS (~237,542, FEW)
      'dwelling_building_size' cat 9  -> DWELLINGS (~5,224,648, MANY)
    The upstream 2026-06-12 "re-process 2022 data" commit FIXED the swap, so the
    feature names now match their contents literally. Therefore 'building_size'
    maps to Geb_* and 'dwelling_building_size' to Wohnung_* columns. Pre-fix cached
    parquets carry the old swapped contents and must be re-downloaded.
    """

    def test_building_size_maps_to_geb_columns(self):
        from cleancensus.z22 import FEATURE_MAP
        targets = [v for (f, c), v in FEATURE_MAP.items()
                   if f == "building_size" and c > 0]
        assert targets, "building_size categories missing from FEATURE_MAP"
        assert all("_Geb_Gebaeudetyp_Groesse" in t for t in targets), targets

    def test_dwelling_building_size_maps_to_wohnung_columns(self):
        from cleancensus.z22 import FEATURE_MAP
        targets = [v for (f, c), v in FEATURE_MAP.items()
                   if f == "dwelling_building_size" and c > 0]
        assert targets, "dwelling_building_size categories missing from FEATURE_MAP"
        assert all("_Wohnung_Gebaeudetyp_Groesse" in t for t in targets), targets


# ---------------------------------------------------------------------------
# Downloads
# ---------------------------------------------------------------------------

class TestDownload:
    """A cached file counts only if it is a readable parquet file."""

    FEATURE = ("population", 0)

    @pytest.fixture
    def server(self, monkeypatch):
        """Stands in for the mirror: serves ``responses`` one after the other."""
        from cleancensus import z22

        responses, requested = [], []

        def urlopen(req, timeout):
            requested.append(req.full_url)
            return io.BytesIO(responses.pop(0))

        monkeypatch.setattr(z22.urllib.request, "urlopen", urlopen)
        monkeypatch.setattr(z22.time, "sleep", lambda s: None)
        return SimpleNamespace(responses=responses, requested=requested)

    @staticmethod
    def _parquet() -> bytes:
        buf = io.BytesIO()
        pd.DataFrame({"x": [1], "y": [2], "value": [3]}).to_parquet(buf)
        return buf.getvalue()

    def _download(self, tmp_path):
        from cleancensus.z22 import download_z22

        path, = download_z22("10km", [self.FEATURE], tmp_path)
        return path

    def test_readable_cached_file_is_kept(self, tmp_path, server):
        (tmp_path / "population_0.parquet").write_bytes(self._parquet())
        self._download(tmp_path)
        assert server.requested == []

    @pytest.mark.parametrize("cut", [0, 4, -20], ids=["empty", "header only", "short"])
    def test_broken_cached_file_is_downloaded_again(self, tmp_path, server, cut):
        good = self._parquet()
        (tmp_path / "population_0.parquet").write_bytes(good[:cut])
        server.responses.append(good)
        path = self._download(tmp_path)
        assert path.read_bytes() == good

    def test_cached_file_with_a_damaged_footer_is_downloaded_again(self, tmp_path, server):
        good = self._parquet()
        size = int.from_bytes(good[-8:-4], "little")
        damaged = good[:-8 - size] + b"\xff" * size + good[-8:]  # length and end mark are intact
        (tmp_path / "population_0.parquet").write_bytes(damaged)
        server.responses.append(good)
        assert self._download(tmp_path).read_bytes() == good

    def test_response_that_is_no_parquet_is_retried(self, tmp_path, server):
        good = self._parquet()
        server.responses += [b"<html>busy</html>", good]
        assert self._download(tmp_path).read_bytes() == good

    def test_failed_download_leaves_no_file(self, tmp_path, server):
        server.responses += [b"<html>busy</html>"] * 3
        with pytest.raises(RuntimeError, match="after 3 attempts"):
            self._download(tmp_path)
        assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("exists", [False, True])
def test_wrong_destatis_folder_from_the_config_stops_before_the_merge(tmp_path, monkeypatch, exists):
    """Without the check, tables without these columns would count as finished."""
    from cleancensus import z22
    from cleancensus.config import load_config

    monkeypatch.setattr(z22, "download_z22", lambda *a, **k: pytest.fail("the merge has started"))
    if exists:
        (tmp_path / "destatsi").mkdir()
    (tmp_path / "c.toml").write_text('[data]\ndestatis_raw_dir = "destatsi"\n', encoding="utf-8")
    with pytest.raises(FileNotFoundError, match=r"destatis_raw_dir.*destatsi"):
        z22.run_merge_z22(load_config(tmp_path / "c.toml"))
