"""Single config contract for the cleancensus pipeline (TOML, stdlib tomllib)."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from cleancensus import names

V8 = "v8_midctrl_dn"
V81 = "v8.1_midctrl_dn"
V9 = "v9_ab90_midctrl_dn"
V82 = "v8.2_midctrl_dn"
V10 = "v10_midctrl_dn"
CLEANCENSUS_2022 = "cleancensus_2022"  # the production version, working name v12
# Each derived version and the finished version it starts from. All but CLEANCENSUS_2022 are superseded.
REFERENCES = {V81: V8, V9: V81, V82: V8, V10: V82, CLEANCENSUS_2022: V8}


def balances_residuals(version_tag: str) -> bool:
    """Whether the version corrects the residuals of another derived version, instead of fitting households."""
    return REFERENCES.get(version_tag) in REFERENCES


@dataclass(frozen=True)
class DenoiseConfig:
    """[denoise] — census denoising switch. load_config sets the default of ``enabled``, see _resolve_denoise;
    an object that is made without a config file has it off."""
    enabled: bool = False
    noise_sd: float = 1.385
    noise_max_shift: int = 4
    learn_share: float = 0.09
    seed: int = 4
    model_path: Path | None = None
    # Household total: its prediction gets a larger error, and small numbers count as measured on the km squares.
    calibrated_households: bool = True

    def parameters(self) -> dict:
        """The values set in the config (JSON types).  They describe the files in work_dir only
        if the denoise stage ran with them; the report of the stage names the values used."""
        return {
            "noise_sd": self.noise_sd,
            "noise_max_shift": self.noise_max_shift,
            "learn_share": self.learn_share,
            "seed": self.seed,
            "model_path": str(self.model_path) if self.model_path is not None else None,
            "calibrated_households": self.calibrated_households,
        }


@dataclass(frozen=True)
class Config:
    # [data]
    inputs_dir: Path
    outputs_dir: Path
    version_tag: str
    # [harmonize]
    topics: list[str]          # resolved topic names (after tiers/"all" expansion)
    derived_tenure: bool
    derived_vacancy: bool
    # [scope]
    mode: str                  # "national" | "subset"
    ars_prefixes: list[str]    # only for subset
    # [run]
    sanity: str                # "fail" | "warn" | "skip"
    write_manifest: bool
    # [stages] — on/off switches for the data-producing stages (full raw->final pipeline).
    # tenure is controlled by [harmonize].derived_tenure, sanity by [run].sanity.
    stages: dict             # {stage_name: bool} over PRODUCER_STAGES
    config_path: Path = field(compare=False)
    # [data] RegioStaR reference — override the BBSR Gebietsstand 31.12.2022 default.
    # Default is the BBSR Referenz Gemeinden Gebietsstand 31.12.2022 workbook in
    # data/raw/regiostar/. The stage stops if it is absent.
    regiostar_ref: Path | None = field(default=None, compare=False)
    regiostar_sheet: str = field(default="", compare=False)
    # [data] sources outside of their default folders, see destatis_raw_dir and
    # gemeinde_controls.run_gemeinde_controls. None means the default.
    destatis_dir: Path | None = field(default=None, compare=False)
    regionaltabellen_xlsx: Path | None = field(default=None, compare=False)
    # [data] external reference file paths for the gemeinde and gender stages.
    # Resolution order: (1) config key if set, (2) data/raw/ local copy.
    # Both default to None — the stages resolve them via _resolve_vg250 / _resolve_1000a_csv.
    vg250_gpkg_path: Path | None = field(default=None, compare=False)
    gemeinde_age_csv_path: Path | None = field(default=None, compare=False)
    # [denoise] — when enabled, all intermediates live in work_denoise/, never in work/.
    denoise: DenoiseConfig = field(default_factory=DenoiseConfig)
    # [harmonize] fit country of birth / citizenship groups as domestic-foreign, then groups.
    two_level_topics: bool = True
    # [harmonize] dwellings by building type: the own values of a cell count in full.
    full_weight_dwelling_types: bool = True
    # [harmonize] buildings by type: the same, and hidden numbers from the dwellings of the row.
    building_types_from_dwellings: bool = True
    # [harmonize] a cell listed with a dash in the owner quote has no owner; false: value missing.
    owner_quote_dash_as_zero: bool = True
    # [harmonize] vacancy of cells without a rate: from dwellings and households; false: rate of the square.
    vacancy_gaps_from_households: bool = True
    # [harmonize] ages: also fit to the eleven fine age groups at 10 km and 1 km; needs their archive.
    fine_age_groups: bool = True
    # [harmonize] inhabited cells without a published household count get the households, dwellings, buildings and
    # families expected for their number of residents.
    fill_hidden_cells: bool = True
    # [harmonize] add the residents outside private households (homes, dormitories) per 100 m cell.
    residents_outside_households: bool = True
    # [harmonize] one-person households, couples, single parents and other households are the same in all
    # household tables.
    shared_household_groups: bool = True
    # [harmonize] every cell gets the owners expected for its kind of cell; needs owner_quote_dash_as_zero.
    expected_owners: bool = True
    # [run] write the consistency report at the end of sanity.
    consistency_report: bool = True
    # Completed national input for the AB90 release chain.
    ab90_reference: str | None = None

    # canonical input file names — prefer new clean names, fall back to legacy names.
    @property
    def path_10(self) -> Path:
        """Return the 10 km input path.

        Preference order (first that exists wins; if neither exists, return the
        canonical clean name so downstream code gets a clear missing-file error):
          1. zensus2022_grid_10km_de_prepared.parquet
          2. zensus2022_grid_10km_de_prepared.pickle  (pickle fallback for parquet)
          3. df10_with_single_years.pickle             (legacy notebook-era name)
        """
        for name in (
            "zensus2022_grid_10km_de_prepared.parquet",
            "zensus2022_grid_10km_de_prepared.pickle",
            "df10_with_single_years.pickle",
        ):
            p = self.inputs_dir / name
            if p.exists():
                return p
        # Neither exists — return canonical clean name (clear error on open)
        return self.inputs_dir / "zensus2022_grid_10km_de_prepared.parquet"

    @property
    def path_1(self) -> Path:
        """Return the 1 km input path.

        Preference order:
          1. zensus2022_grid_1km_de_prepared.parquet
          2. cells_1km_with_binneds.parquet  (legacy notebook-era name)
        """
        for name in (
            "zensus2022_grid_1km_de_prepared.parquet",
            "cells_1km_with_binneds.parquet",
        ):
            p = self.inputs_dir / name
            if p.exists():
                return p
        return self.inputs_dir / "zensus2022_grid_1km_de_prepared.parquet"

    @property
    def path_100(self) -> Path:
        """Return the 100 m input path.

        Preference order:
          1. zensus2022_grid_100m_de_prepared.parquet
          2. cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet
             (legacy notebook-era name)
        """
        for name in (
            "zensus2022_grid_100m_de_prepared.parquet",
            "cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet",
        ):
            p = self.inputs_dir / name
            if p.exists():
                return p
        return self.inputs_dir / "zensus2022_grid_100m_de_prepared.parquet"

    @property
    def work_dir(self) -> Path:
        """Directory for chained intermediate artifacts of the full raw->prepared pipeline
        (S1..S8). Each producer stage reads its predecessor's output here and writes its own.
        Defaults to a sibling of inputs_dir so it is gitignored under data/."""
        if self.version_tag == V8:
            return self.inputs_dir.parent / "work_denoise" / "v8_reference"
        return self.inputs_dir.parent / ("work_denoise" if self.denoise.enabled else "work")

    @property
    def resolved_path_10(self) -> Path:
        """Prefer the work_dir artifact when the producer stage is enabled (full-mode chain),
        else fall back to the prepared file in inputs_dir.

        When stage 'ages' is enabled, the ages stage writes
        work_dir/df10_with_single_years.parquet (parquet format).
        Otherwise falls back to cfg.path_10 (pickle in inputs_dir).
        """
        if self.stages.get("ages", False):
            return names.resolve(self.work_dir, names.work("ages", "10km"))
        return self.path_10

    @property
    def resolved_path_1(self) -> Path:
        """Prefer the work_dir artifact when the producer stage is enabled (full-mode chain),
        else fall back to the prepared file in inputs_dir.

        When stage 'topics8' is enabled, the topics8 stage writes
        work_dir/cells_1km_with_binneds.parquet.
        Otherwise falls back to cfg.path_1.
        """
        if self.stages.get("topics8", False):
            return names.resolve(self.work_dir, names.work("topics8", "1km"))
        return self.path_1

    @property
    def resolved_path_100(self) -> Path:
        """Prefer the work_dir artifact when the producer stage is enabled (full-mode chain),
        else fall back to the prepared file in inputs_dir.

        When stage 'regiostar' is enabled, the regiostar stage writes
        work_dir/cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet.
        Otherwise falls back to cfg.path_100.
        """
        if self.stages.get("regiostar", False):
            return names.resolve(self.work_dir, names.work("regiostar", "100m"))
        return self.path_100

    @property
    def destatis_raw_dir(self) -> Path:
        """Directory containing the 23 Destatis CSV ZIPs (fetched by tools/download_raw_data.sh).
        Set by [data].destatis_raw_dir; defaults to data/raw/destatis (sibling of
        inputs_dir, gitignored).
        Create it and populate it before enabling the merge stage.
        """
        if self.destatis_dir is not None:
            return self.destatis_dir
        return self.inputs_dir.parent / "raw" / "destatis"

    @property
    def out_1(self) -> Path:
        return self.outputs_dir / names.output("1km", self.version_tag)

    @property
    def out_100(self) -> Path:
        return self.outputs_dir / names.output("100m", self.version_tag)


# Data-producing stages, in execution order. The first 8 cover the full path from the
# raw Zensus 2022 grid CSVs to the prepared 100m cell table (ported from the archived
# notebooks); "extend" is the additional-topics harmonization. tenure/sanity are NOT
# here (driven by [harmonize].derived_tenure and [run].sanity respectively).
PRODUCER_STAGES = (
    "merge", "totals", "ages", "gemeinde", "gender", "topics8", "aggs", "regiostar",
    "extend",
)


# Every section and key a config may contain. load_config refuses anything else, so a
# misspelled key cannot be ignored.
KNOWN_KEYS = {
    "data": ("inputs_dir", "outputs_dir", "version_tag", "destatis_raw_dir", "ab90_reference",
             "regionaltabellen_xlsx", "regiostar_ref", "regiostar_sheet",
             "vg250_gpkg_path", "gemeinde_age_csv_path"),
    "harmonize": ("topics", "tiers", "derived_tenure", "derived_vacancy", "two_level_topics",
                  "full_weight_dwelling_types", "building_types_from_dwellings", "owner_quote_dash_as_zero",
                  "vacancy_gaps_from_households", "fine_age_groups",
                  "fill_hidden_cells", "residents_outside_households", "shared_household_groups",
                  "expected_owners"),
    "scope": ("mode", "ars_prefixes"),
    "run": ("sanity", "write_manifest", "consistency_report"),
    "stages": PRODUCER_STAGES,
    "denoise": tuple(DenoiseConfig.__dataclass_fields__),
}
# The on/off keys among them. bool("false") is True, so they must be TOML booleans.
SWITCHES = ("derived_tenure", "derived_vacancy", "two_level_topics", "full_weight_dwelling_types",
            "building_types_from_dwellings", "owner_quote_dash_as_zero", "vacancy_gaps_from_households",
            "fine_age_groups", "fill_hidden_cells", "residents_outside_households",
            "shared_household_groups", "expected_owners", "write_manifest", "consistency_report", "enabled",
            "calibrated_households", *PRODUCER_STAGES)


def _check_keys(raw: dict) -> None:
    unknown = set(raw) - set(KNOWN_KEYS)
    if unknown:
        raise ValueError(f"unknown section(s) or keys outside of a section: {sorted(unknown)}; "
                         f"valid sections: {list(KNOWN_KEYS)}")
    for section, values in raw.items():
        if not isinstance(values, dict):
            raise ValueError(f"{section!r} must be a section [{section}], got {values!r}")
        unknown = set(values) - set(KNOWN_KEYS[section])
        if unknown:
            what = "stage(s)" if section == "stages" else "key(s)"
            raise ValueError(f"[{section}] unknown {what}: {sorted(unknown)}; "
                             f"valid: {list(KNOWN_KEYS[section])}")
        for key, value in values.items():
            if key in SWITCHES and not isinstance(value, bool):
                raise ValueError(f"[{section}] {key} must be true or false without quotes, "
                                 f"got {value!r}")


def check_expected_owners(expected_owners: bool, owner_quote_dash_as_zero: bool) -> None:
    """Refuse the expected owners without the reading of the dash. For ``load_config`` and a Config built in code."""
    if expected_owners and not owner_quote_dash_as_zero:
        raise ValueError("[harmonize] expected_owners = true needs owner_quote_dash_as_zero = true: the expected "
                         "number of owners reads a dash in the owner quote as zero owners")


def _resolve_stages(stages_cfg: dict) -> dict:
    # default: only the additional-topics harmonization runs (today's behavior); the
    # raw->prepared stages are off until explicitly enabled (they consume raw CSVs).
    resolved = {s: False for s in PRODUCER_STAGES}
    resolved["extend"] = True
    for name, on in stages_cfg.items():
        resolved[name] = bool(on)
    return resolved


def _resolve_denoise(denoise: dict, repo_root: Path, version_tag: str,
                     stages: dict) -> DenoiseConfig:
    # default: on in every run from the raw data. Prepared input files would mix denoised and
    # published values, so there it is off.
    off = [s for s in PRODUCER_STAGES if s != "extend" and not stages[s]]
    values = {"enabled": not off, **denoise}
    convert = {
        "enabled": bool, "noise_sd": float, "noise_max_shift": int, "learn_share": float,
        "seed": int, "model_path": lambda p: (repo_root / p).resolve(), "calibrated_households": bool,
    }
    d = DenoiseConfig(**{key: convert[key](value) for key, value in values.items()})
    if d.noise_sd <= 0:
        raise ValueError(f"[denoise] noise_sd must be > 0, got {d.noise_sd}")
    if d.noise_max_shift < 0:
        raise ValueError(f"[denoise] noise_max_shift must be >= 0, got {d.noise_max_shift}")
    if denoise:
        from cleancensus.denoise import Noise, published_given_true
        try:
            published_given_true(Noise(sd=d.noise_sd, max_shift=d.noise_max_shift))
        except ValueError as error:
            raise ValueError(f"[denoise] noise_sd, noise_max_shift: {error}") from error
    if not 0 < d.learn_share <= 1:
        raise ValueError(f"[denoise] learn_share must be in (0, 1], got {d.learn_share}")
    denoised = version_tag.endswith("_dn") or version_tag == CLEANCENSUS_2022
    if d.enabled and not denoised:
        by_default = "" if "enabled" in denoise else " by default"
        raise ValueError(
            f"[denoise] is on{by_default} and requires a [data] version_tag ending in '_dn' "
            f"(got {version_tag!r}), so a run never overwrites a file without denoising. "
            f"Use version_tag = '{version_tag}_dn', or [denoise] enabled = false for a run without denoising")
    if denoised and not d.enabled:
        needed = f" and all raw->prepared stages in [stages]; off: {off}" if off else ""
        raise ValueError(
            f"[data] version_tag {version_tag!r}: this name marks denoised files (ending '_dn' or a release) and "
            f"requires [denoise] enabled = true{needed}")
    if d.enabled and off:
        raise ValueError(
            f"[denoise] enabled requires all raw->prepared stages in [stages]; off: {off}. "
            f"Without them the outputs would mix denoised and prepared inputs")
    return d


def _resolve_topics(harmonize: dict) -> list[str]:
    from cleancensus.topics import RAW_TOPICS, MID_CONTROLLABLE_DEFAULT

    all_names = [name for topics in RAW_TOPICS.values() for name, _, _, _ in topics]
    has_topics = "topics" in harmonize
    has_tiers = "tiers" in harmonize
    if has_topics and has_tiers:
        raise ValueError("[harmonize] set either 'topics' or 'tiers', not both")
    if has_topics:
        sel = harmonize["topics"]
        if sel == "all":
            return all_names
        unknown = set(sel) - set(all_names)
        if unknown:
            raise ValueError(f"Unknown topic names: {sorted(unknown)}; catalog has {sorted(all_names)}")
        return list(sel)
    if has_tiers:
        tiers = set(harmonize["tiers"])
        unknown_tiers = tiers - set(RAW_TOPICS)
        if unknown_tiers:
            raise ValueError(f"Unknown tiers: {sorted(unknown_tiers)}; catalog has {sorted(RAW_TOPICS)}")
        return [name for tier, topics in RAW_TOPICS.items() if tier in tiers
                for name, _, _, _ in topics]
    return list(MID_CONTROLLABLE_DEFAULT)


def load_config(path: str | Path) -> Config:
    path = Path(path).resolve()
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    _check_keys(raw)

    data = raw.get("data", {})
    harmonize = raw.get("harmonize", {})
    scope = raw.get("scope", {})
    run = raw.get("run", {})

    owner_quote_dash_as_zero = bool(harmonize.get("owner_quote_dash_as_zero", True))
    expected_owners = bool(harmonize.get("expected_owners", owner_quote_dash_as_zero))
    check_expected_owners(expected_owners, owner_quote_dash_as_zero)

    mode = scope.get("mode", "national")
    if mode not in ("national", "subset"):
        raise ValueError(f"[scope] mode must be 'national' or 'subset', got {mode!r}")
    ars = [str(a) for a in scope.get("ars_prefixes", [])]
    if mode == "subset" and not ars:
        raise ValueError("[scope] mode='subset' requires non-empty ars_prefixes")
    if mode == "national" and ars:
        raise ValueError("[scope] ars_prefixes is only allowed with mode='subset'")

    sanity = run.get("sanity", "fail")
    if sanity not in ("fail", "warn", "skip"):
        raise ValueError(f"[run] sanity must be 'fail'|'warn'|'skip', got {sanity!r}")

    repo_root = path.parent
    inputs_dir = (repo_root / data.get("inputs_dir", "data/inputs")).resolve()
    outputs_dir = (repo_root / data.get("outputs_dir", "data/outputs")).resolve()

    def optional_path(key: str) -> Path | None:
        return (repo_root / data[key]).resolve() if key in data else None

    # RegioStaR reference: explicit TOML override, otherwise None (enrich.py auto-discovers)
    regiostar_ref_raw = data.get("regiostar_ref", None)
    regiostar_ref: Path | None = (
        (repo_root / regiostar_ref_raw).resolve() if regiostar_ref_raw is not None else None
    )
    regiostar_sheet: str = str(data.get("regiostar_sheet", ""))

    # External reference file paths for gemeinde and gender stages.
    # None means the stage will use the data/raw/ local copy.
    vg250_raw = data.get("vg250_gpkg_path", None)
    vg250_gpkg_path: Path | None = (
        (repo_root / vg250_raw).resolve() if vg250_raw is not None else None
    )
    gemeinde_csv_raw = data.get("gemeinde_age_csv_path", None)
    gemeinde_age_csv_path: Path | None = (
        (repo_root / gemeinde_csv_raw).resolve() if gemeinde_csv_raw is not None else None
    )

    version_tag = str(data.get("version_tag", "v2"))
    stages = _resolve_stages(raw.get("stages", {}))
    denoise = _resolve_denoise(raw.get("denoise", {}), repo_root, version_tag, stages)
    reference = data.get("ab90_reference")
    if reference is not None or version_tag in REFERENCES:
        if version_tag not in REFERENCES or reference != REFERENCES[version_tag]:
            pairs = " or ".join(f"{source} -> {target}" for target, source in REFERENCES.items())
            raise ValueError(f"Expected {pairs}")
        if (mode != "national" or sanity != "fail" or not run.get("consistency_report", True)
                or not run.get("write_manifest", True)):
            raise ValueError("AB90 requires national mode, sanity=fail, consistency report and manifest")

    return Config(
        inputs_dir=inputs_dir,
        outputs_dir=outputs_dir,
        version_tag=version_tag,
        ab90_reference=reference,
        topics=_resolve_topics(harmonize),
        # default: on, unless extend is off, whose files they add their columns to
        derived_tenure=bool(harmonize.get("derived_tenure", stages["extend"])),
        derived_vacancy=bool(harmonize.get("derived_vacancy", stages["extend"])),
        mode=mode,
        ars_prefixes=ars,
        sanity=sanity,
        write_manifest=bool(run.get("write_manifest", True)),
        stages=stages,
        config_path=path,
        destatis_dir=optional_path("destatis_raw_dir"),
        regionaltabellen_xlsx=optional_path("regionaltabellen_xlsx"),
        regiostar_ref=regiostar_ref,
        regiostar_sheet=regiostar_sheet,
        vg250_gpkg_path=vg250_gpkg_path,
        gemeinde_age_csv_path=gemeinde_age_csv_path,
        denoise=denoise,
        two_level_topics=bool(harmonize.get("two_level_topics", True)),
        full_weight_dwelling_types=bool(harmonize.get("full_weight_dwelling_types", True)),
        building_types_from_dwellings=bool(harmonize.get("building_types_from_dwellings", True)),
        owner_quote_dash_as_zero=owner_quote_dash_as_zero,
        vacancy_gaps_from_households=bool(harmonize.get("vacancy_gaps_from_households", True)),
        fine_age_groups=bool(harmonize.get("fine_age_groups", True)),
        fill_hidden_cells=bool(harmonize.get("fill_hidden_cells", True)),
        residents_outside_households=bool(harmonize.get("residents_outside_households", True)),
        shared_household_groups=bool(harmonize.get("shared_household_groups", True)),
        expected_owners=expected_owners,
        consistency_report=bool(run.get("consistency_report", True)),
    )
