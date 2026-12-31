import textwrap
from dataclasses import replace
from pathlib import Path

import pytest

from cleancensus import config
from cleancensus.config import CLEANCENSUS_2022, load_config
from cleancensus.pipeline import plan

REPO = Path(__file__).resolve().parent.parent
SHIPPED = sorted([*REPO.glob("config*.toml"), *REPO.glob("superseded/config*.toml")])


def _write(tmp_path, body):
    p = tmp_path / "config.toml"
    p.write_text(textwrap.dedent(body), encoding="utf-8")
    return p


def test_defaults(tmp_path):
    cfg = load_config(_write(tmp_path, ""))
    assert cfg.topics == ["Whg_Gebaeudetyp", "HH_Seniorenstatus"]
    assert cfg.mode == "national"
    assert cfg.sanity == "fail"
    assert cfg.derived_tenure is True
    assert cfg.derived_vacancy is True
    assert cfg.version_tag == "v2"
    assert cfg.out_1.name == "zensus2022_grid_1km_de_v2.parquet"


def test_owners_and_vacancy_stay_off_without_the_files_they_extend(tmp_path):
    """A config that only assembles the raw tables, as in docs/RAW_DOWNLOAD.md."""
    cfg = load_config(_write(tmp_path, "[stages]\nmerge = true\nextend = false\n"))
    assert (cfg.derived_tenure, cfg.derived_vacancy) == (False, False)
    cfg = load_config(_write(tmp_path, "[harmonize]\nderived_tenure = true\n[stages]\nextend = false\n"))
    assert (cfg.derived_tenure, cfg.derived_vacancy) == (True, False)


def test_topics_all_expands_catalog(tmp_path):
    cfg = load_config(_write(tmp_path, """
        [harmonize]
        topics = "all"
    """))
    assert len(cfg.topics) == 14


def test_tiers_selector(tmp_path):
    cfg = load_config(_write(tmp_path, """
        [harmonize]
        tiers = [2]
    """))
    assert cfg.topics == ["HH_Seniorenstatus", "HH_Familientyp", "Pers_Staatsangehoerigkeit"]


def test_tiers_1_and_2_resolves_to_nine_topics(tmp_path):
    cfg = load_config(_write(tmp_path, """
        [harmonize]
        tiers = [1, 2]
    """))
    assert len(cfg.topics) == 9
    assert set(cfg.topics) == {
        "Geb_Gebaeudetyp", "Geb_AnzahlWohnungen", "Geb_Baujahr", "Geb_Energietraeger",
        "Whg_Gebaeudetyp", "Whg_Heizungsart",
        "HH_Seniorenstatus", "HH_Familientyp", "Pers_Staatsangehoerigkeit",
    }


def test_topics_and_tiers_conflict(tmp_path):
    with pytest.raises(ValueError, match="not both"):
        load_config(_write(tmp_path, """
            [harmonize]
            topics = ["HH_Seniorenstatus"]
            tiers = [1]
        """))


def test_unknown_topic_raises(tmp_path):
    with pytest.raises(ValueError, match="Unknown topic names"):
        load_config(_write(tmp_path, """
            [harmonize]
            topics = ["Nope"]
        """))


@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: p.name)
def test_dwellings_and_buildings_by_type_are_harmonized_together(path):
    """Harmonizing only the dwellings leaves cells with apartments but no apartment building."""
    topics = load_config(path).topics
    assert "Whg_Gebaeudetyp" not in topics or "Geb_Gebaeudetyp" in topics


def test_the_example_plans_on_prepared_inputs(tmp_path):
    """A copy, so that no file of this checkout has a say."""
    example = tmp_path / "config.toml"
    example.write_text((REPO / "config.example.toml").read_text(encoding="utf-8"), encoding="utf-8")
    actions = {stage["name"]: stage["action"] for stage in plan(load_config(example))}
    assert [name for name, action in actions.items() if action == "run"] == [
        "extend_1km", "extend_100m", "tenure", "vacancy", "sanity"]


def test_subset_requires_prefixes(tmp_path):
    with pytest.raises(ValueError, match="requires non-empty ars_prefixes"):
        load_config(_write(tmp_path, """
            [scope]
            mode = "subset"
        """))


def test_national_rejects_prefixes(tmp_path):
    with pytest.raises(ValueError, match="only allowed with"):
        load_config(_write(tmp_path, """
            [scope]
            ars_prefixes = ["03101"]
        """))


def test_bad_sanity_mode(tmp_path):
    with pytest.raises(ValueError, match="sanity"):
        load_config(_write(tmp_path, """
            [run]
            sanity = "maybe"
        """))


# ---------------------------------------------------------------------------
# RegioStaR config wiring tests
# ---------------------------------------------------------------------------

def test_regiostar_ref_defaults_to_none(tmp_path):
    """regiostar_ref defaults to None (enrich.py auto-discovers the BBSR 2022 file)."""
    cfg = load_config(_write(tmp_path, ""))
    assert cfg.regiostar_ref is None


def test_regiostar_sheet_defaults_to_empty(tmp_path):
    """regiostar_sheet defaults to empty string (triggers auto-detect in enrich.py)."""
    cfg = load_config(_write(tmp_path, ""))
    assert cfg.regiostar_sheet == ""


def test_regiostar_ref_toml_override(tmp_path):
    """[data].regiostar_ref in TOML is resolved relative to the config file."""
    cfg = load_config(_write(tmp_path, """
        [data]
        regiostar_ref = "data/raw/regiostar/bbsr-referenz-gebietsstand-2022.xlsx"
    """))
    assert cfg.regiostar_ref is not None
    # Should be an absolute path resolved from tmp_path
    assert cfg.regiostar_ref.is_absolute()
    assert cfg.regiostar_ref.name == "bbsr-referenz-gebietsstand-2022.xlsx"


def test_regiostar_sheet_toml_override(tmp_path):
    """[data].regiostar_sheet in TOML is passed through as-is."""
    cfg = load_config(_write(tmp_path, """
        [data]
        regiostar_sheet = "Gemeindereferenz (inkl. Kreise)"
    """))
    assert cfg.regiostar_sheet == "Gemeindereferenz (inkl. Kreise)"


# ---------------------------------------------------------------------------
# Stage-gated input resolution tests (resolved_path_10 / _1 / _100)
# ---------------------------------------------------------------------------

def _write_with_stages(tmp_path, stages_toml: str = "") -> object:
    """Helper: write config and create work_dir with dummy parquet artifacts."""
    body = stages_toml
    return _write(tmp_path, body)


# ---------------------------------------------------------------------------
# path_10 / path_1 / path_100 — canonical name preference + legacy fallback
# ---------------------------------------------------------------------------

def test_path_10_prefers_canonical_parquet(tmp_path):
    """path_10 returns canonical .parquet name when it exists."""
    cfg = load_config(_write(tmp_path, ""))
    canonical = cfg.inputs_dir / "zensus2022_grid_10km_de_prepared.parquet"
    canonical.parent.mkdir(parents=True, exist_ok=True)
    canonical.touch()
    assert cfg.path_10 == canonical
    assert cfg.path_10.name == "zensus2022_grid_10km_de_prepared.parquet"


def test_path_10_legacy_fallback(tmp_path):
    """path_10 falls back to legacy pickle when canonical names absent."""
    cfg = load_config(_write(tmp_path, ""))
    legacy = cfg.inputs_dir / "df10_with_single_years.pickle"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.touch()
    assert cfg.path_10 == legacy
    assert cfg.path_10.suffix == ".pickle"


def test_path_10_canonical_preferred_over_legacy(tmp_path):
    """path_10 prefers canonical parquet even when legacy file also exists."""
    cfg = load_config(_write(tmp_path, ""))
    cfg.inputs_dir.mkdir(parents=True, exist_ok=True)
    canonical = cfg.inputs_dir / "zensus2022_grid_10km_de_prepared.parquet"
    legacy = cfg.inputs_dir / "df10_with_single_years.pickle"
    canonical.touch()
    legacy.touch()
    assert cfg.path_10 == canonical


def test_path_10_no_file_returns_canonical(tmp_path):
    """path_10 returns canonical name when neither file exists (clear missing-file error)."""
    cfg = load_config(_write(tmp_path, ""))
    assert cfg.path_10.name == "zensus2022_grid_10km_de_prepared.parquet"


def test_path_1_prefers_canonical(tmp_path):
    """path_1 returns canonical parquet when it exists."""
    cfg = load_config(_write(tmp_path, ""))
    canonical = cfg.inputs_dir / "zensus2022_grid_1km_de_prepared.parquet"
    canonical.parent.mkdir(parents=True, exist_ok=True)
    canonical.touch()
    assert cfg.path_1 == canonical


def test_path_1_legacy_fallback(tmp_path):
    """path_1 falls back to legacy name when canonical absent."""
    cfg = load_config(_write(tmp_path, ""))
    legacy = cfg.inputs_dir / "cells_1km_with_binneds.parquet"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.touch()
    assert cfg.path_1 == legacy
    assert "cells_1km_with_binneds" in cfg.path_1.name


def test_path_1_canonical_preferred_over_legacy(tmp_path):
    """path_1 prefers canonical even when legacy also exists."""
    cfg = load_config(_write(tmp_path, ""))
    cfg.inputs_dir.mkdir(parents=True, exist_ok=True)
    canonical = cfg.inputs_dir / "zensus2022_grid_1km_de_prepared.parquet"
    legacy = cfg.inputs_dir / "cells_1km_with_binneds.parquet"
    canonical.touch()
    legacy.touch()
    assert cfg.path_1 == canonical


def test_path_100_prefers_canonical(tmp_path):
    """path_100 returns canonical parquet when it exists."""
    cfg = load_config(_write(tmp_path, ""))
    canonical = cfg.inputs_dir / "zensus2022_grid_100m_de_prepared.parquet"
    canonical.parent.mkdir(parents=True, exist_ok=True)
    canonical.touch()
    assert cfg.path_100 == canonical


def test_path_100_legacy_fallback(tmp_path):
    """path_100 falls back to legacy name when canonical absent."""
    cfg = load_config(_write(tmp_path, ""))
    legacy = (
        cfg.inputs_dir
        / "cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet"
    )
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.touch()
    assert cfg.path_100 == legacy
    assert "regiostar" in cfg.path_100.name


def test_path_100_canonical_preferred_over_legacy(tmp_path):
    """path_100 prefers canonical even when legacy also exists."""
    cfg = load_config(_write(tmp_path, ""))
    cfg.inputs_dir.mkdir(parents=True, exist_ok=True)
    canonical = cfg.inputs_dir / "zensus2022_grid_100m_de_prepared.parquet"
    legacy = (
        cfg.inputs_dir
        / "cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet"
    )
    canonical.touch()
    legacy.touch()
    assert cfg.path_100 == canonical


# --- resolved_path_10 ---

def test_resolved_path_10_fallback(tmp_path):
    """Stage 'ages' disabled (default) -> resolved_path_10 returns path_10 (inputs_dir)."""
    cfg = load_config(_write(tmp_path, ""))
    # stage 'ages' is off by default; no files exist -> canonical name returned
    assert not cfg.stages["ages"]
    assert cfg.resolved_path_10 == cfg.path_10
    assert cfg.resolved_path_10.name == "zensus2022_grid_10km_de_prepared.parquet"


def test_resolved_path_10_legacy_fallback_via_resolved(tmp_path):
    """resolved_path_10 picks up legacy file when canonical absent (stage 'ages' off)."""
    cfg = load_config(_write(tmp_path, ""))
    legacy = cfg.inputs_dir / "df10_with_single_years.pickle"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.touch()
    assert not cfg.stages["ages"]
    assert cfg.resolved_path_10 == legacy
    assert cfg.resolved_path_10.suffix == ".pickle"


def test_resolved_path_10_prefers_work_when_stage_enabled(tmp_path):
    """Stage 'ages' enabled + work_dir artifact present -> resolved_path_10 returns work_dir path."""
    cfg = load_config(_write(tmp_path, """
        [stages]
        ages = true
    """))
    work_artifact = cfg.work_dir / "df10_with_single_years.parquet"
    work_artifact.parent.mkdir(parents=True, exist_ok=True)
    work_artifact.touch()
    assert cfg.stages["ages"]
    assert cfg.resolved_path_10 == work_artifact
    assert cfg.resolved_path_10.suffix == ".parquet"


def test_resolved_path_10_ignores_work_when_stage_disabled(tmp_path):
    """KEY safety test: work_dir artifact exists but stage 'ages' is off -> inputs_dir path returned."""
    cfg = load_config(_write(tmp_path, ""))
    # Create the work artifact — must NOT be picked up when stage is disabled
    work_artifact = cfg.work_dir / "df10_with_single_years.parquet"
    work_artifact.parent.mkdir(parents=True, exist_ok=True)
    work_artifact.touch()
    assert not cfg.stages["ages"]
    assert cfg.resolved_path_10 == cfg.path_10  # falls back to inputs_dir path


# --- resolved_path_1 ---

def test_resolved_path_1_fallback(tmp_path):
    """Stage 'topics8' disabled (default) -> resolved_path_1 returns path_1 (inputs_dir)."""
    cfg = load_config(_write(tmp_path, ""))
    assert not cfg.stages["topics8"]
    assert cfg.resolved_path_1 == cfg.path_1
    # When no file exists, returns canonical name
    assert cfg.resolved_path_1.name == "zensus2022_grid_1km_de_prepared.parquet"


def test_resolved_path_1_legacy_fallback_via_resolved(tmp_path):
    """resolved_path_1 picks up legacy file when canonical absent (stage 'topics8' off)."""
    cfg = load_config(_write(tmp_path, ""))
    legacy = cfg.inputs_dir / "cells_1km_with_binneds.parquet"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.touch()
    assert not cfg.stages["topics8"]
    assert cfg.resolved_path_1 == legacy
    assert "cells_1km_with_binneds" in cfg.resolved_path_1.name


def test_resolved_path_1_prefers_work_when_stage_enabled(tmp_path):
    """Stage 'topics8' enabled -> resolved_path_1 returns work_dir path."""
    cfg = load_config(_write(tmp_path, """
        [stages]
        topics8 = true
    """))
    work_artifact = cfg.work_dir / "cells_1km_with_binneds.parquet"
    work_artifact.parent.mkdir(parents=True, exist_ok=True)
    work_artifact.touch()
    assert cfg.stages["topics8"]
    assert cfg.resolved_path_1 == work_artifact


def test_resolved_path_1_ignores_work_when_stage_disabled(tmp_path):
    """KEY safety test: work_dir artifact exists but stage 'topics8' is off -> inputs_dir path returned."""
    cfg = load_config(_write(tmp_path, ""))
    work_artifact = cfg.work_dir / "cells_1km_with_binneds.parquet"
    work_artifact.parent.mkdir(parents=True, exist_ok=True)
    work_artifact.touch()
    assert not cfg.stages["topics8"]
    assert cfg.resolved_path_1 == cfg.path_1


# --- resolved_path_100 ---

def test_resolved_path_100_fallback(tmp_path):
    """Stage 'regiostar' disabled (default) -> resolved_path_100 returns path_100 (inputs_dir)."""
    cfg = load_config(_write(tmp_path, ""))
    assert not cfg.stages["regiostar"]
    assert cfg.resolved_path_100 == cfg.path_100
    # When no file exists, returns canonical name
    assert cfg.resolved_path_100.name == "zensus2022_grid_100m_de_prepared.parquet"


def test_resolved_path_100_legacy_fallback_via_resolved(tmp_path):
    """resolved_path_100 picks up legacy file when canonical absent (stage 'regiostar' off)."""
    cfg = load_config(_write(tmp_path, ""))
    legacy = (
        cfg.inputs_dir
        / "cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet"
    )
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.touch()
    assert not cfg.stages["regiostar"]
    assert cfg.resolved_path_100 == legacy
    assert "regiostar" in cfg.resolved_path_100.name


def test_resolved_path_100_prefers_work_when_stage_enabled(tmp_path):
    """Stage 'regiostar' enabled -> resolved_path_100 returns work_dir path."""
    cfg = load_config(_write(tmp_path, """
        [stages]
        regiostar = true
    """))
    work_artifact = (
        cfg.work_dir
        / "cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet"
    )
    work_artifact.parent.mkdir(parents=True, exist_ok=True)
    work_artifact.touch()
    assert cfg.stages["regiostar"]
    assert cfg.resolved_path_100 == work_artifact


def test_resolved_path_100_ignores_work_when_stage_disabled(tmp_path):
    """KEY safety test: work_dir artifact exists but stage 'regiostar' is off -> inputs_dir path returned."""
    cfg = load_config(_write(tmp_path, ""))
    work_artifact = (
        cfg.work_dir
        / "cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet"
    )
    work_artifact.parent.mkdir(parents=True, exist_ok=True)
    work_artifact.touch()
    assert not cfg.stages["regiostar"]
    assert cfg.resolved_path_100 == cfg.path_100


# ---------------------------------------------------------------------------
# Optional source paths, unknown keys, on/off switches
# ---------------------------------------------------------------------------

def test_optional_source_paths_are_read(tmp_path):
    cfg = load_config(_write(tmp_path, """
        [data]
        destatis_raw_dir = "zips"
        regionaltabellen_xlsx = "tables/regional.xlsx"
    """))
    assert cfg.destatis_raw_dir == (tmp_path / "zips").resolve()
    assert cfg.regionaltabellen_xlsx == (tmp_path / "tables" / "regional.xlsx").resolve()


def test_optional_source_paths_keep_their_defaults(tmp_path):
    cfg = load_config(_write(tmp_path, ""))
    assert cfg.destatis_raw_dir == cfg.inputs_dir.parent / "raw" / "destatis"
    assert cfg.regionaltabellen_xlsx is None    # gemeinde_controls uses data/raw/regionaltabellen


@pytest.mark.parametrize("body,unknown,valid", [
    ("[harmonise]\ntopics = 'all'\n", "harmonise", "harmonize"),
    ("version_tag = 'x'\n", "version_tag", "data"),
    ("[data]\nversiontag = 'x'\n", "versiontag", "version_tag"),
    ("[harmonize]\nderived_tenur = true\n", "derived_tenur", "derived_tenure"),
    ("[scope]\nars = ['03101']\n", "ars", "ars_prefixes"),
    ("[run]\nmanifest = false\n", "manifest", "write_manifest"),
    ("[denoise]\nsd = 1.0\n", "sd", "noise_sd"),
])
def test_unknown_names_are_refused(tmp_path, body, unknown, valid):
    with pytest.raises(ValueError, match="unknown") as error:
        load_config(_write(tmp_path, body))
    assert f"'{unknown}'" in str(error.value) and f"'{valid}'" in str(error.value)


def test_section_must_be_a_table(tmp_path):
    with pytest.raises(ValueError, match="'data' must be a section"):
        load_config(_write(tmp_path, "data = 'data/inputs'\n"))


@pytest.mark.parametrize("section,key", [
    ("harmonize", "derived_tenure"), ("harmonize", "derived_vacancy"), ("harmonize", "fine_age_groups"),
    ("harmonize", "building_types_from_dwellings"), ("harmonize", "fill_hidden_cells"),
    ("harmonize", "residents_outside_households"), ("harmonize", "shared_household_groups"),
    ("harmonize", "expected_owners"),
    ("run", "write_manifest"), ("run", "consistency_report"), ("stages", "merge"), ("stages", "extend"),
    ("denoise", "enabled"), ("denoise", "calibrated_households"),
])
@pytest.mark.parametrize("value", ['"false"', "0"])
def test_switches_must_be_real_booleans(tmp_path, section, key, value):
    with pytest.raises(ValueError, match=rf"\[{section}\] {key} must be true or false"):
        load_config(_write(tmp_path, f"[{section}]\n{key} = {value}\n"))


class _Section(dict):
    """An empty section that notes which keys are asked for, and with which default."""
    def __init__(self):
        super().__init__()
        self.asked = {}

    def get(self, key, default=None):
        self.asked[key] = default
        return default

    def __contains__(self, key):
        self.asked.setdefault(key, None)
        return False


def test_the_keys_that_load_config_reads_are_the_known_ones(tmp_path, monkeypatch):
    """A key that is read but not listed could not be set; one that is listed but not read would have no effect."""
    sections = {name: _Section() for name in ("data", "harmonize", "scope", "run")}
    monkeypatch.setattr(config.tomllib, "load", lambda f: dict(sections))
    load_config(_write(tmp_path, ""))
    for name, section in sections.items():
        assert set(section.asked) == set(config.KNOWN_KEYS[name]), name
        switches = {key for key, default in section.asked.items() if isinstance(default, bool)}
        assert switches == set(section.asked) & set(config.SWITCHES), name


RAW_TO_PREPARED = ("merge", "totals", "ages", "gemeinde", "gender", "topics8", "aggs", "regiostar")
ALL_STAGES_ON = "[stages]\n" + "".join(f"{s} = true\n" for s in RAW_TO_PREPARED)


@pytest.mark.parametrize("denoise", ["", "[denoise]\nseed = 5\n"])
def test_denoise_is_on_by_default_in_a_run_from_the_raw_data(tmp_path, denoise):
    cfg = load_config(_write(tmp_path, '[data]\nversion_tag = "v4_dn"\n' + denoise + ALL_STAGES_ON))
    assert cfg.denoise.enabled is True
    assert cfg.work_dir.name == "work_denoise"


@pytest.mark.parametrize("body", ["", ALL_STAGES_ON.replace("gender = true", "gender = false"),
                                  "[denoise]\nenabled = false\n" + ALL_STAGES_ON],
                         ids=["prepared inputs", "one stage off", "switched off"])
def test_denoise_is_off_without_the_raw_data_or_on_request(tmp_path, body):
    cfg = load_config(_write(tmp_path, body))
    assert cfg.denoise.enabled is False
    assert cfg.work_dir.name == "work"


def test_a_config_without_the_mark_is_told_both_ways_out(tmp_path):
    with pytest.raises(ValueError, match=r"on by default .*version_tag = 'v3_dn', or \[denoise\] enabled = false"):
        load_config(_write(tmp_path, '[data]\nversion_tag = "v3"\n' + ALL_STAGES_ON))


def test_denoise_uses_its_own_work_dir(tmp_path):
    cfg = load_config(_write(tmp_path, '[data]\nversion_tag = "v4_dn"\n[denoise]\nenabled = true\n' + ALL_STAGES_ON))
    assert cfg.work_dir.name == "work_denoise"
    assert cfg.denoise.noise_sd == 1.385


def test_household_total_is_calibrated_unless_switched_off(tmp_path):
    assert load_config(_write(tmp_path, "")).denoise.calibrated_households is True
    off = load_config(_write(tmp_path, "[denoise]\ncalibrated_households = false\n")).denoise
    assert off.calibrated_households is False and off.parameters()["calibrated_households"] is False


def test_denoise_needs_a_marked_version_tag(tmp_path):
    with pytest.raises(ValueError, match="_dn"):
        load_config(_write(tmp_path, '[data]\nversion_tag = "v3"\n[denoise]\nenabled = true\n'))


@pytest.mark.parametrize("denoise", ["", "[denoise]\nseed = 5\n", "[denoise]\nenabled = false\n"])
def test_marked_version_tag_needs_denoise(tmp_path, denoise):
    with pytest.raises(ValueError, match="_dn"):
        load_config(_write(tmp_path, '[data]\nversion_tag = "v4_dn"\n' + denoise))


def test_denoise_needs_the_raw_to_prepared_stages(tmp_path):
    body = '[data]\nversion_tag = "v4_dn"\n[denoise]\nenabled = true\n'
    with pytest.raises(ValueError, match="'merge'.*'regiostar'"):  # all off by default
        load_config(_write(tmp_path, body))
    for off in RAW_TO_PREPARED:
        stages = ALL_STAGES_ON.replace(f"{off} = true", f"{off} = false")
        with pytest.raises(ValueError, match=rf"\['{off}'\]"):
            load_config(_write(tmp_path, body + stages))
    load_config(_write(tmp_path, body + ALL_STAGES_ON + "extend = false\n"))


@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: p.name)
def test_shipped_configs_switch_everything_on(path):
    """Only the comparative config_mid_controls.toml disables denoising on a full run."""
    cfg = load_config(path)
    from_raw = all(cfg.stages[s] for s in RAW_TO_PREPARED)
    denoised = from_raw and path.name != "config_mid_controls.toml"
    assert cfg.denoise.enabled == (cfg.version_tag.endswith("_dn") or cfg.version_tag == CLEANCENSUS_2022) == denoised
    assert cfg.derived_tenure and cfg.derived_vacancy


def test_the_two_mid_configs_differ_only_in_the_denoising():
    with_it, without = (load_config(REPO / name) for name in ("config_base_grids.toml", "config_mid_controls.toml"))
    # The numbers of the tags can differ: the rule for the household total only changed the file with denoising.
    assert [cfg.version_tag.split("_", 1)[1] for cfg in (with_it, without)] == ["midctrl_dn", "midctrl"]
    assert replace(with_it, version_tag=without.version_tag, denoise=without.denoise) == without


def test_denoise_rejects_unknown_keys(tmp_path):
    with pytest.raises(ValueError, match="noise_std"):
        load_config(_write(tmp_path, "[denoise]\nnoise_std = 2\n"))


@pytest.mark.parametrize("body", [
    "noise_sd = 0", "noise_sd = -1", "noise_max_shift = -1",
    "learn_share = 0", "learn_share = 1.5",
])
def test_denoise_rejects_impossible_values(tmp_path, body):
    with pytest.raises(ValueError):
        load_config(_write(tmp_path, f"[denoise]\n{body}\n"))


@pytest.mark.parametrize("body", ["noise_max_shift = 0", "noise_max_shift = 2", "noise_sd = 2.9",
                                  "noise_sd = 1.8\nnoise_max_shift = 3"])
def test_denoise_rejects_noise_without_a_table(tmp_path, body):
    with pytest.raises(ValueError, match=r"\[denoise\] noise_sd, noise_max_shift: .*average 0"):
        load_config(_write(tmp_path, f"[denoise]\n{body}\n"))


@pytest.mark.parametrize("body", ["noise_max_shift = 3", "noise_sd = 2.8"])
def test_denoise_accepts_noise_with_a_table(tmp_path, body):
    load_config(_write(tmp_path, f"[denoise]\n{body}\n"))


def test_denoise_model_path_is_relative_to_config(tmp_path):
    cfg = load_config(_write(tmp_path, '[denoise]\nmodel_path = "m/model.json"\n'))
    assert cfg.denoise.model_path == (tmp_path / "m" / "model.json").resolve()


def test_two_level_topics_default_on_and_switch(tmp_path):
    assert load_config(_write(tmp_path, "")).two_level_topics is True
    cfg = load_config(_write(tmp_path, """
        [harmonize]
        two_level_topics = false
    """))
    assert cfg.two_level_topics is False


@pytest.mark.parametrize("switch", ["full_weight_dwelling_types", "building_types_from_dwellings"])
def test_type_switches_default_on_and_switch(tmp_path, switch):
    assert getattr(load_config(_write(tmp_path, "")), switch) is True
    assert getattr(load_config(_write(tmp_path, f"[harmonize]\n{switch} = false\n")), switch) is False


def test_owner_quote_dash_as_zero_default_on_and_switch(tmp_path):
    assert load_config(_write(tmp_path, "")).owner_quote_dash_as_zero is True
    cfg = load_config(_write(tmp_path, """
        [harmonize]
        owner_quote_dash_as_zero = false
    """))
    assert cfg.owner_quote_dash_as_zero is False


@pytest.mark.parametrize("switch", ["fill_hidden_cells", "residents_outside_households",
                                    "shared_household_groups", "expected_owners"])
def test_small_cell_switches_default_on_and_switch(tmp_path, switch):
    assert getattr(load_config(_write(tmp_path, "")), switch) is True
    assert getattr(load_config(_write(tmp_path, f"[harmonize]\n{switch} = false\n")), switch) is False


def test_expected_owners_follows_the_reading_of_the_dash(tmp_path):
    assert load_config(_write(tmp_path, "")).expected_owners is True
    assert load_config(_write(tmp_path, "[harmonize]\nowner_quote_dash_as_zero = false\n")).expected_owners is False
    assert load_config(_write(tmp_path, "[harmonize]\nexpected_owners = false\n")).owner_quote_dash_as_zero is True
    with pytest.raises(ValueError, match="expected_owners.*owner_quote_dash_as_zero"):
        load_config(_write(tmp_path, "[harmonize]\nexpected_owners = true\nowner_quote_dash_as_zero = false\n"))


def test_vacancy_gaps_from_households_default_on_and_switch(tmp_path):
    assert load_config(_write(tmp_path, "")).vacancy_gaps_from_households is True
    cfg = load_config(_write(tmp_path, """
        [harmonize]
        vacancy_gaps_from_households = false
    """))
    assert cfg.vacancy_gaps_from_households is False


def test_fine_age_groups_default_on_and_switch(tmp_path):
    assert load_config(_write(tmp_path, "")).fine_age_groups is True
    cfg = load_config(_write(tmp_path, """
        [harmonize]
        fine_age_groups = false
    """))
    assert cfg.fine_age_groups is False


def test_consistency_report_default_on_and_switch(tmp_path):
    assert load_config(_write(tmp_path, "")).consistency_report is True
    cfg = load_config(_write(tmp_path, """
        [run]
        consistency_report = false
    """))
    assert cfg.consistency_report is False
