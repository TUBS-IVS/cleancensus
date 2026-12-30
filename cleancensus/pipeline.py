"""Stage registry and runner for the full cleancensus pipeline.

The pipeline is a dependency graph of stages spanning the whole path from the raw
Zensus 2022 grid CSVs to the final prepared/harmonized cell table:

    merge -> [denoise] -> totals -> ages_1km -> ages_100m -> gemeinde -> gender -> topics8_100m
                          |                                              ^
                          +-> topics8_1km -------------------------------+
                          |       |
                          |       v
                          +-> extend_1km ------------------------------------+
                                                                             v
          topics8_100m -> aggs -> regiostar -----------------------> extend_100m
                                                     -> tenure -> vacancy -> sanity

Each stage declares the stages whose outputs it reads (``deps``). The runner starts a
stage as soon as every enabled stage it (transitively) depends on is done, so stages
without a data dependency on each other overlap: topics8_1km and extend_1km only need
the 10km/1km ages output and run while ages_100m and the 100m chain are still going.
A stage that is the only one runnable runs in-process, exactly as a sequential runner
would; when several are runnable, each runs in its own process (true parallelism - the
per-parent loops are pure Python and would contend for the GIL in threads).

Each stage also declares whether it is enabled (from the resolved Config), whether its
output already exists (caching), and how to run. Stages whose port from the archived
notebooks is not finished yet are marked ``implemented=False`` and raise a clear error
only if a config actually enables them.

Implemented raw->prepared stages (R3, R4, R5, R6):
  - merge       : ingest from z22data GitHub mirror (JsLth), build merged per-level tables (R3)
  - denoise     : denoised age, household-size and household-total counts per 100m cell
  - totals      : collapse population total columns + proportional cross-level adjustment (R3)
  - ages_1km    : single-year ages: 10km fit + 10km->1km downscale (R4)
  - ages_100m   : single-year ages: 1km->100m downscale (R4)
  - gemeinde    : spatial join of BKG VG250 Gemeinde polygons -> ARS/Land/Kreis/... (R5)
  - gender      : male/female split via GENESIS 1000A-2027 Gemeinde shares + orphan backfill (R5)
  - topics8_1km : 8-topic categorical downscale 10km->1km
  - topics8_100m: 8-topic categorical downscale 1km->100m + orphan imputation
  - aggs        : decade-binned gendered age aggregates + totals (reconstructed, R6)
  - regiostar   : BBSR RegioStaR 2022 municipality classification join (reconstructed, R6)
  - extend_1km / extend_100m : additional topics, stage_a (10km->1km) / stage_b (1km->100m)

denoise (gated by ``[denoise].enabled``, not ``[stages]``) reads the merged tables and
writes denoised 100 m values to work_dir; ages_100m, topics8_100m and extend_100m wait for it.

tenure, vacancy and sanity are not "producer" stages: tenure is gated by
``[harmonize].derived_tenure``, vacancy by ``[harmonize].derived_vacancy``,
and sanity by ``[run].sanity`` (skip = off).
"""
from __future__ import annotations

import json
import logging
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from typing import Callable

from cleancensus import names
from cleancensus.atomic import replacing
from cleancensus.config import Config, DenoiseConfig
from cleancensus.logsetup import get_logger

log = get_logger("pipeline")


@dataclass(frozen=True)
class Stage:
    name: str
    desc: str
    enabled: Callable[[Config], bool]
    run: Callable[[Config], object]          # returns None, or int (sanity failure count)
    is_complete: Callable[[Config], bool] = lambda cfg: False
    implemented: bool = True
    deps: tuple[str, ...] = ()               # stages whose outputs this stage reads


# --- helpers ---------------------------------------------------------------

def _denoising(cfg: Config) -> bool:
    return getattr(cfg, "denoise", DenoiseConfig()).enabled


def _final_100m_path(cfg: Config):
    """Where the 100m output of the extend stage lands (subset writes a *_SUBSET file)."""
    if cfg.mode == "subset":
        return cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
    return cfg.out_100


def _extend_1km_complete(cfg: Config) -> bool:
    return cfg.out_1.exists()


def _extend_100m_complete(cfg: Config) -> bool:
    files = [_final_100m_path(cfg)]
    if _denoising(cfg):
        from cleancensus.denoise_stage import kept_files
        files += kept_files(cfg)
    return all(f.exists() for f in files)


def _tenure_complete(cfg: Config) -> bool:
    import pyarrow.parquet as pq

    out100 = _final_100m_path(cfg)
    if not out100.exists():
        return False
    names = set(pq.ParquetFile(out100).schema_arrow.names)
    return "EigentuemerHH_Tenure_100m-Gitter" in names


def _vacancy_complete(cfg: Config) -> bool:
    import pyarrow.parquet as pq

    out100 = _final_100m_path(cfg)
    if not out100.exists():
        return False
    names = set(pq.ParquetFile(out100).schema_arrow.names)
    return "BewohntWhg_Leerstand_100m-Gitter" in names


def _not_implemented(stage_name: str, phase: str):
    def _run(cfg: Config):
        raise NotImplementedError(
            f"stage '{stage_name}' is planned (refactor phase {phase}) but not yet "
            f"implemented. Disable it in [stages] or supply the prepared input files "
            f"and run only 'extend'."
        )
    return _run


# --- registry --------------------------------------------------------------

def _producer_enabled(name: str):
    return lambda cfg: cfg.stages.get(name, False)


# Registry order is a topological order of ``deps`` (checked at import); it is the
# display order and defines the ``--from`` window. It keeps the bab5899 stage order
# with split stages in place of the originals (ages, topics8, extend), so every
# existing ``--from`` command covers the same work. The scheduler follows ``deps``,
# not this order: topics8_1km still starts as soon as ages_1km is done.
REGISTRY: tuple[Stage, ...] = (
    Stage("merge", "z22data parquets -> merged per-level tables (10km/1km/100m)",
          _producer_enabled("merge"), None),
    Stage("denoise", "denoised age and household counts of the 100m cells (switch [denoise])",
          _denoising, None, deps=("merge",)),
    Stage("totals", "collapse pop totals + proportional adjustment across levels",
          _producer_enabled("totals"), None, deps=("merge",)),
    Stage("ages_1km", "single-year ages AGE_0..AGE_100: 10km fit + 10km->1km (trust-mixed IPF)",
          _producer_enabled("ages"), None, deps=("totals",)),
    Stage("ages_100m", "single-year ages AGE_0..AGE_100: 1km->100m downscale",
          _producer_enabled("ages"), None, deps=("ages_1km", "denoise")),
    Stage("gemeinde", "join Gemeinde/Kreis/ARS attributes onto 100m cells",
          _producer_enabled("gemeinde"), None, deps=("ages_100m",)),
    Stage("gender", "male/female age split at 100m + orphan backfill",
          _producer_enabled("gender"), None, deps=("gemeinde",)),
    Stage("topics8_1km", "8-topic categorical downscale 10km->1km",
          _producer_enabled("topics8"), None, deps=("ages_1km",)),
    Stage("topics8_100m", "8-topic categorical downscale 1km->100m + orphan imputation",
          _producer_enabled("topics8"), None, deps=("gender", "topics8_1km", "denoise")),
    Stage("aggs", "M_AGE/F_AGE binned aggregate columns",
          _producer_enabled("aggs"), None, deps=("topics8_100m",)),
    Stage("regiostar", "join RegioStaR 2022 classification",
          _producer_enabled("regiostar"), None, deps=("aggs",)),
    Stage("extend_1km", "harmonize the additional topics, stage_a 10km->1km",
          _producer_enabled("extend"), None, _extend_1km_complete,
          deps=("ages_1km", "topics8_1km")),
    Stage("extend_100m", "harmonize the additional topics, stage_b 1km->100m",
          _producer_enabled("extend"), None, _extend_100m_complete,
          deps=("extend_1km", "regiostar", "denoise")),
    Stage("tenure", "derive owner/renter households from Eigentuemerquote",
          lambda cfg: cfg.derived_tenure, None, _tenure_complete, deps=("extend_100m",)),
    Stage("vacancy", "derive occupied/vacant dwellings from Leerstandsquote",
          lambda cfg: cfg.derived_vacancy, None, _vacancy_complete, deps=("tenure",)),
    Stage("sanity", "invariant checks on the produced output",
          lambda cfg: cfg.sanity != "skip", None,
          lambda cfg: False, deps=("vacancy",)),  # never cached
)


def _run_totals(cfg: Config):
    from cleancensus.ingest_totals import run_totals
    run_totals(cfg)


def _totals_complete(cfg: Config) -> bool:
    from cleancensus.ingest_totals import totals_complete
    return totals_complete(cfg)


def _run_ages_1km(cfg: Config):
    from cleancensus.ages_stage import run_ages_1km
    run_ages_1km(cfg)


def _ages_1km_complete(cfg: Config) -> bool:
    from cleancensus.ages_stage import ages_1km_complete
    return ages_1km_complete(cfg)


def _run_ages_100m(cfg: Config):
    from cleancensus.ages_stage import run_ages_100m
    run_ages_100m(cfg)


def _ages_100m_complete(cfg: Config) -> bool:
    from cleancensus.ages_stage import ages_100m_complete
    return ages_100m_complete(cfg)


def _run_merge(cfg: Config):
    from cleancensus.z22 import run_merge_z22
    run_merge_z22(cfg)


def _merge_complete(cfg: Config) -> bool:
    from cleancensus.z22 import merge_complete
    return merge_complete(cfg)


def _run_denoise(cfg: Config):
    from cleancensus.denoise_stage import run_denoise
    run_denoise(cfg)


def _denoise_complete(cfg: Config) -> bool:
    from cleancensus.denoise_stage import denoise_complete
    return denoise_complete(cfg)


def _run_gemeinde(cfg: Config):
    from cleancensus.gemeinde_stage import run_gemeinde
    run_gemeinde(cfg)


def _gemeinde_complete(cfg: Config) -> bool:
    from cleancensus.gemeinde_stage import gemeinde_complete
    return gemeinde_complete(cfg)


def _run_gender(cfg: Config):
    from cleancensus.gender_stage import run_gender
    run_gender(cfg)


def _gender_complete(cfg: Config) -> bool:
    from cleancensus.gender_stage import gender_complete
    return gender_complete(cfg)


def _run_topics8_1km(cfg: Config):
    from cleancensus.topics8 import run_topics8_1km_stage
    run_topics8_1km_stage(cfg)


def _topics8_1km_complete(cfg: Config) -> bool:
    return names.resolve(cfg.work_dir, names.work("topics8", "1km")).exists()


def _run_topics8_100m(cfg: Config):
    from cleancensus.topics8 import run_topics8_100m_stage
    run_topics8_100m_stage(cfg)


def _topics8_100m_complete(cfg: Config) -> bool:
    return names.resolve(cfg.work_dir, names.work("topics8", "100m")).exists()


def _run_aggs(cfg: Config):
    from cleancensus.enrich import run_aggs
    run_aggs(cfg)


def _run_regiostar(cfg: Config):
    from cleancensus.enrich import run_regiostar
    run_regiostar(cfg)


def _aggs_complete(cfg: Config) -> bool:
    from cleancensus.enrich import aggs_complete
    return aggs_complete(cfg)


def _regiostar_complete(cfg: Config) -> bool:
    from cleancensus.enrich import regiostar_complete
    return regiostar_complete(cfg)


def _run_extend_1km(cfg: Config):
    from cleancensus.stages import run_stage_a
    run_stage_a(cfg)


def _run_extend_100m(cfg: Config):
    from cleancensus.stages import run_stage_b
    if not _denoising(cfg):
        run_stage_b(cfg)
        return
    from cleancensus.denoise_stage import keep_with_outputs, kept_files
    # Only the report goes: it is copied last, so without it the output counts as unfinished.
    # The model may be the input of this very run (``model_path``); it is replaced atomically.
    kept_files(cfg)[1].unlink(missing_ok=True)
    run_stage_b(cfg)
    keep_with_outputs(cfg)


def _add_columns(run, cfg: Config):
    """Run tenure or vacancy, which only add columns to the two files of the extend stages.

    With denoising the files keep their times, which tell ``_outdated`` when the extend
    stages wrote them. The 1 km file is also shared by national and subset runs of a tag.
    """
    files = (cfg.out_1, _final_100m_path(cfg)) if _denoising(cfg) else ()
    times = {f: (f.stat().st_atime_ns, f.stat().st_mtime_ns) for f in files}
    try:
        run(cfg)
    finally:
        for f, ns in times.items():
            os.utime(f, ns=ns)


def _run_tenure(cfg: Config):
    from cleancensus.tenure import run_tenure
    _add_columns(run_tenure, cfg)


def _run_vacancy(cfg: Config):
    from cleancensus.vacancy import run_vacancy
    _add_columns(run_vacancy, cfg)


def _run_sanity(cfg: Config) -> int:
    from cleancensus.sanity import run_sanity
    return run_sanity(cfg)


# wire the implemented run callables (kept out of the literal to avoid import cost on import)
_RUN = {
    "merge": _run_merge,
    "denoise": _run_denoise,
    "totals": _run_totals,
    "ages_1km": _run_ages_1km,
    "ages_100m": _run_ages_100m,
    "gemeinde": _run_gemeinde,
    "topics8_1km": _run_topics8_1km,
    "gender": _run_gender,
    "topics8_100m": _run_topics8_100m,
    "aggs": _run_aggs,
    "regiostar": _run_regiostar,
    "extend_1km": _run_extend_1km,
    "extend_100m": _run_extend_100m,
    "tenure": _run_tenure,
    "vacancy": _run_vacancy,
    "sanity": _run_sanity,
}
_IS_COMPLETE = {
    "merge": _merge_complete,
    "denoise": _denoise_complete,
    "totals": _totals_complete,
    "ages_1km": _ages_1km_complete,
    "ages_100m": _ages_100m_complete,
    "gemeinde": _gemeinde_complete,
    "topics8_1km": _topics8_1km_complete,
    "gender": _gender_complete,
    "topics8_100m": _topics8_100m_complete,
    "aggs": _aggs_complete,
    "regiostar": _regiostar_complete,
    "vacancy": _vacancy_complete,
}
REGISTRY = tuple(
    Stage(s.name, s.desc, s.enabled, _RUN.get(s.name, s.run),
          _IS_COMPLETE.get(s.name, s.is_complete), s.implemented, s.deps)
    for s in REGISTRY
)

STAGE_NAMES = tuple(s.name for s in REGISTRY)

# Backward-compat aliases for --from (old name -> new first sub-stage)
_FROM_ALIASES: dict[str, str] = {
    "topics8": "topics8_1km",
    "ages": "ages_1km",
    "extend": "extend_1km",
}


def _ancestors(registry) -> dict[str, frozenset[str]]:
    """Transitive dependencies of every stage. Raises on unknown deps, cycles, or a
    registry order that is not topological."""
    by_name = {s.name: s for s in registry}
    position = {s.name: i for i, s in enumerate(registry)}
    out: dict[str, frozenset[str]] = {}
    for s in registry:  # topological order: every dep is already resolved
        acc: set[str] = set()
        for d in s.deps:
            if d not in by_name:
                raise ValueError(f"stage {s.name!r} depends on unknown stage {d!r}")
            if position[d] >= position[s.name]:
                raise ValueError(
                    f"registry order is not topological: {s.name!r} depends on later {d!r}")
            acc.add(d)
            acc |= out[d]
        out[s.name] = frozenset(acc)
    return out


_ANCESTORS = _ancestors(REGISTRY)


# --- planning & execution --------------------------------------------------

_RAW_STAGES = tuple(n for n in STAGE_NAMES if n not in ("extend_1km", "extend_100m", "tenure", "vacancy", "sanity"))

_LEVELS_WRITTEN = {"merge": names.LEVELS, "totals": names.LEVELS, "ages_1km": ("10km", "1km"),
                   "topics8_1km": ("1km",)}  # all other stages with work files: 100m


def _outputs(name: str, cfg: Config) -> list[Path]:
    """The files whose existence the completeness check of a stage looks at."""
    if name == "extend_1km":
        return [cfg.out_1]
    if name in ("extend_100m", "tenure", "vacancy"):
        return [_final_100m_path(cfg)]
    return [names.resolve(cfg.work_dir, names.work(name.split("_")[0], level))
            for level in _LEVELS_WRITTEN.get(name, ("100m",))]


def _outdated(name: str, cfg: Config, actions: dict[str, str]) -> bool:
    """Whether a finished stage rests on files that have changed since.

    That is so if an enabled stage before it runs in this plan or has a file newer than the
    oldest one of this stage.  Never looked at while denoising is off.
    """
    if not _denoising(cfg):
        return False
    before = [a for a in _ANCESTORS.get(name, ()) if actions.get(a, "skip-disabled") != "skip-disabled"]
    if any(actions[a] == "run" for a in before):
        return True
    written = min(f.stat().st_mtime_ns for f in _outputs(name, cfg))
    return any(f.exists() and f.stat().st_mtime_ns > written for a in before for f in _outputs(a, cfg))


def _check_denoised_input(cfg: Config, actions: dict[str, str]) -> None:
    """Refuse a --from run that would write files from the denoised values of another config."""
    if actions.get("denoise") != "skip-cached" or not any(
            action == "run" and name != "sanity" and "denoise" in _ANCESTORS.get(name, ())
            for name, action in actions.items()):
        return
    from cleancensus.denoise_stage import denoise_mismatch
    reason = denoise_mismatch(cfg)
    if reason:
        raise ValueError(f"--from skips the stage denoise, but {reason}. "
                         f"Start without --from, or with --from denoise")


@contextmanager
def _naming(path: Path):
    """pyarrow's errors for a damaged file do not say which one it is."""
    try:
        yield
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc


def _birth_fit_mismatch(path: Path, level: str, two_level: bool) -> bool:
    """Whether the Geburtsland values in ``path`` come from the other fit than ``two_level``.

    Two steps: Deutschland + Ausland give the adjusted total. The former fit: all six
    categories together do. Without foreign-born persons both hold.
    """
    import pandas as pd
    import pyarrow.parquet as pq

    from cleancensus.harmonization import build_topic_specs_for_level
    from cleancensus.hierarchy import split_hierarchy

    spec = next(s for s in build_topic_specs_for_level(level) if s.name == "Geburtsland")
    total = spec.child_row_total_col + "_adj"
    columns = [*spec.child_cat_cols, total]
    with _naming(path):
        if not set(columns) <= set(pq.read_schema(path).names):
            log.warning("%s has no complete Geburtsland columns, its fit is not checked", path)
            return False
        sums = pd.read_parquet(path, columns=columns).astype(float).sum()
    if two_level:
        return sums[split_hierarchy(spec)[0].child_cat_cols].sum() < 0.999 * sums[total]
    return sums[spec.child_cat_cols].sum() > 1.001 * sums[total]


def _switch_on(stages, actions: dict[str, str]) -> str:
    """The part of a hint that names the switched-off stages among those to run, or nothing."""
    off = dict.fromkeys(n.split("_")[0] for n in stages if actions.get(n) == "skip-disabled")
    return f"with {', '.join(f'{key} = true' for key in off)} in [stages] and " if off else "with "


def _first_old_table(cfg: Config, actions: dict[str, str], source: dict[str, str | None],
                     is_old: Callable[[str], object], skip: tuple[str, ...] = ()) -> tuple[str, str] | None:
    """The first stage whose cached work file is of the other fit and in use, and how to repeat it.

    ``source``: the stages whose work files carry the values, in registry order, and the stage each
    one takes them from, also when that stage is switched off. The files of the stages in ``skip`` do
    not matter in this run; they only count for where to start again.
    """
    # These read the output files. Only a subset run takes tenure and vacancy from the 100 m table.
    no_reader = ("sanity", "tenure", "vacancy") if cfg.mode == "national" else ("sanity",)
    for stage in source:
        if stage in skip:
            continue
        action = actions.get(stage)
        if action == "skip-cached":
            used = any(a == "run" and name not in no_reader and stage in _ANCESTORS.get(name, ())
                       for name, a in actions.items())
        elif action == "skip-disabled" or (
                # A subset run of topics8_100m writes a file of its own; aggs reads the national one.
                stage == "topics8_100m" and action == "run" and cfg.mode == "subset"):
            used = any(actions.get(reader) == "run" for reader, read in source.items() if read == stage)
        else:
            used = False
        if not used or not is_old(stage):
            continue
        # Repeating this stage helps only if the file it reads is there and of the right fit.
        repeat = [stage]
        while (before := source[repeat[0]]) and (
                not all(f.exists() for f in _outputs(before, cfg)) or is_old(before)):
            repeat.insert(0, before)
        # Start there, or before it at the first stage whose own file is still to be written.
        start = next(n for n in STAGE_NAMES if n == repeat[0] or actions.get(n) == "run")
        national = cfg.mode == "subset" and STAGE_NAMES.index(start) <= STAGE_NAMES.index("topics8_100m")
        return stage, (f"{_switch_on(repeat, actions)}--from {start.split('_')[0]} --force"
                       f"{' and a config with mode = "national"' if national else ''}")
    return None


# The stages whose work files carry Geburtsland and the households into the output, and whose file each one reads.
_TOPICS8_SOURCE = {"topics8_1km": None, "topics8_100m": "topics8_1km", "aggs": "topics8_100m", "regiostar": "aggs"}


def _check_birth_fit(cfg: Config, actions: dict[str, str]) -> None:
    """Refuse a run that would build on country-of-birth values of the other fit."""
    def is_old(stage: str) -> bool:
        path, = _outputs(stage, cfg)
        level = "1km" if stage == "topics8_1km" else "100m"
        return path.exists() and _birth_fit_mismatch(path, level, cfg.two_level_topics)

    found = _first_old_table(cfg, actions, _TOPICS8_SOURCE, is_old)
    if found:
        stage, repeat = found
        two_level = cfg.two_level_topics
        fits = {True: "fitted in two steps (Deutschland/Ausland first, then the foreign groups)",
                False: "of the former fit (all six columns side by side)"}
        raise ValueError(
            f"{_outputs(stage, cfg)[0]} holds country-of-birth values {fits[not two_level]}, but the config asks for "
            f"values {fits[two_level]}. Compute them again {repeat}, or, if all cached tables are of that "
            f"fit, keep them with [harmonize] two_level_topics = {str(not two_level).lower()}")


def _check_household_fit(cfg: Config, actions: dict[str, str]) -> None:
    """Refuse a run that would build on household tables made with other rules (hidden cells, shared groups).

    Also on prepared inputs of extend. These can be an earlier output, which holds the adjusted households, too.
    """
    from cleancensus.harmonization import build_topic_specs_for_level
    from cleancensus.hidden_cells import is_filled, residents_column
    from cleancensus.shared_groups import LIVING, SIZE, is_shared

    @cache
    def other_rules(path: Path, level: str) -> dict[str, bool]:
        """The switches that ``path`` was not made with as the config asks, with the value that fits it."""
        if not path.exists():
            return {}
        specs = {spec.name: spec for spec in build_topic_specs_for_level(level)}
        total, present, found = specs[SIZE].child_row_total_col, _columns_of(path), {}
        for switch, check, columns in (
                ("fill_hidden_cells", is_filled, [residents_column(level), total, f"{total}_adj"]),
                ("shared_household_groups", is_shared, [specs[name].child_cat_cols[0] for name in (SIZE, LIVING)])):
            if missing := [c for c in columns if c not in present]:
                log.warning("%s has no column %s, its household tables are not checked for %s",
                            path, ", ".join(missing), switch)
                continue
            with _naming(path):
                made_with = check(path, level)  # None: no row tells
            if made_with not in (None, getattr(cfg, switch)):
                found[switch] = made_with
        return found

    def table(stage: str) -> tuple[Path, str]:
        return _outputs(stage, cfg)[0], "1km" if stage == "topics8_1km" else "100m"

    found = _first_old_table(cfg, actions, _TOPICS8_SOURCE, lambda stage: other_rules(*table(stage)))
    if found:
        old, tables = table(found[0]), "cached"
        again = f"Compute them again {found[1]}"
    else:
        prepared = [(getattr(cfg, path), level) for level, stage, path in (("1km", "topics8", "resolved_path_1"),
                                                                           ("100m", "regiostar", "resolved_path_100"))
                    if actions.get(f"extend_{level}") == "run" and not cfg.stages.get(stage)]
        old, tables = next((p for p in prepared if other_rules(*p)), None), "prepared"
        if not old:
            return
        again = ("No stage of this config writes this file: compute it again with the current version of CleanCensus "
                 "and the settings of this config")
    rules = other_rules(*old)
    made_with = ", ".join(f"{k} = {str(v).lower()}" for k, v in rules.items())
    wanted = ", ".join(f"{k} = {str(not v).lower()}" for k, v in rules.items())
    raise ValueError(f"{old[0]} holds household tables made with {made_with}, but the config asks for {wanted}. "
                     f"{again}, or, if all {tables} tables are like that, keep them with [harmonize] {made_with}")


# The same for the ages. The merged and total tables carry the published classes of the fit.
_AGE_SOURCE = {"merge": None, "totals": "merge", "ages_1km": "totals", "ages_100m": "ages_1km",
               "gemeinde": "ages_100m", "gender": "gemeinde", "topics8_1km": "ages_1km",
               "topics8_100m": "gender", "aggs": "topics8_100m", "regiostar": "aggs"}
_TEENS = ["GITTER_ID_1km", "AGE_16", "AGE_17"]  # what the check of the 100 m tables reads
_MAX_MOVED = 0.01  # rounding moves nobody, the other fit about 9 % of the 16- and 17-year-olds


def _columns_of(path: Path) -> list[str]:
    import pyarrow.parquet as pq

    from cleancensus.stages import load_frame

    with _naming(path):
        # the 10 km and 1 km ages can be notebook-era pickles
        return list(pq.read_schema(path).names if path.suffix == ".parquet" else load_frame(path).columns)


def _teens_per_square(path: Path):
    """Persons of 16 and 17 years per 1 km square."""
    import pandas as pd

    from cleancensus.stages import load_frame

    with _naming(path):
        table = pd.read_parquet(path, columns=_TEENS) if path.suffix == ".parquet" else load_frame(path)
    persons = table.groupby("GITTER_ID_1km")[["AGE_16", "AGE_17"]].sum().sum(axis=1)
    return persons.groupby(persons.index.astype(str).str.strip()).sum()


def _moved_teens(cells, squares) -> float:
    """Share of the 16- and 17-year-olds who live in another 1 km square in ``cells`` than in ``squares``."""
    import pandas as pd

    both = pd.concat([cells, squares], axis=1, join="inner").to_numpy()
    if not len(both):
        return 1.0  # tables of different areas
    moved, persons = abs(both[:, 0] - both[:, 1]).sum() / 2, both[:, 1].sum()
    return moved / persons if persons else float(moved > 0)


def _check_age_fit(cfg: Config, actions: dict[str, str]) -> None:
    """Refuse a run that would build on ages of the other fit: with or without the fine age groups.

    The 10 km and 1 km tables show their fit by their columns. The 100 m tables have no such columns.
    They belong to the 1 km age table if the persons of each square have the same ages in both.
    """
    from cleancensus.ages_stage import fine_age_mismatch

    @cache
    def teens(path: Path):
        return _teens_per_square(path)

    def without_ages(path: Path) -> tuple[Path, str, bool] | None:
        missing = [c for c in _TEENS if c not in _columns_of(path)]
        return (path, f"has no column {', '.join(missing)}, so nobody can tell how its ages were fitted",
                False) if missing else None

    @cache
    def mismatch(stage: str) -> tuple[Path, str, bool] | None:
        """The table that is not of the wanted fit, the reason, and whether the other value of the switch fits it."""
        levels = _LEVELS_WRITTEN.get(stage, ("100m",))
        if levels != ("100m",):
            for level, path in zip(levels, _outputs(stage, cfg)):
                if level == "100m" or not path.exists():
                    continue
                found = fine_age_mismatch(_columns_of(path), level, cfg.fine_age_groups)
                if found:
                    return path, *found
                if (stage, level) == ("ages_1km", "1km") and (unclear := without_ages(path)):
                    return unclear
            return None

        path, = _outputs(stage, cfg)
        squares = names.resolve(cfg.work_dir, names.work("ages", "1km"))
        if not path.exists():
            return None
        if unclear := without_ages(path):
            return unclear
        if actions.get("ages_1km") == "run":
            return path, f"is cached, but the 1 km ages it belongs to ({squares}) are to be computed in this run", False
        if not squares.exists():
            return path, f"cannot be checked, because the 1 km ages it belongs to are missing ({squares})", False
        coarse = mismatch("ages_1km")
        if coarse:
            return path, f"belongs to {coarse[0]}, which {coarse[1]}", coarse[2]
        moved = _moved_teens(teens(path), teens(squares))
        if moved > _MAX_MOVED:
            return path, (f"holds other ages than {squares}: {100 * moved:.1f} % of the 16- and 17-year-olds "
                          f"live in another square"), True
        return None

    # Without the stage ages nothing is fitted to the published classes of these tables.
    skip = ("merge", "totals") if actions.get("ages_1km") == "skip-disabled" else ()
    found = _first_old_table(cfg, actions, _AGE_SOURCE, mismatch, skip)
    if found:
        stage, repeat = found
        path, reason, other_fit = mismatch(stage)
        fits = {True: "with the fine age groups", False: "without the fine age groups"}
        keep = (f", or, if all cached tables are of the fit {fits[not cfg.fine_age_groups]}, keep them with "
                f"[harmonize] fine_age_groups = {str(not cfg.fine_age_groups).lower()}") if other_fit else ""
        raise ValueError(f"{path} {reason}. The config asks for ages fitted {fits[cfg.fine_age_groups]}. "
                         f"Compute them again {repeat}{keep}")


# The same for the municipal keys, which gemeinde writes and all 100 m stages behind it copy.
_KEY_SOURCE = {"gemeinde": None, "gender": "gemeinde", "topics8_100m": "gender", "aggs": "topics8_100m",
               "regiostar": "aggs"}


def _check_municipal_keys(cfg: Config, actions: dict[str, str]) -> None:
    """Refuse a run that would build on municipal keys from before they were brought to the census date.

    That goes for the work files and for a finished national output. A subset output has no such column.
    """
    def is_old(path: Path) -> bool:
        import pandas as pd

        from cleancensus.gemeinde_stage import ARS_NEW_COLS, ARS_SINCE_VG250

        key = ARS_NEW_COLS[0]
        if not path.exists():
            return False
        if key not in _columns_of(path):
            log.warning("%s has no column %s, its municipal keys are not checked", path, key)
            return False
        with _naming(path):
            keys = pd.read_parquet(path, columns=[key])[key]
        return bool(keys.astype(str).isin(ARS_SINCE_VG250).any())

    found = _first_old_table(cfg, actions, _KEY_SOURCE, lambda stage: is_old(*_outputs(stage, cfg)))
    if found:
        path, repeat = _outputs(found[0], cfg)[0], found[1]
    elif (actions.get("extend_100m", "run") != "run" and cfg.mode == "national"
          and any(actions.get(s) == "run" for s in ("tenure", "vacancy", "sanity")) and is_old(cfg.out_100)):
        path = cfg.out_100
        repeat = f"{_switch_on(['ages_100m', *_KEY_SOURCE, 'extend_100m'], actions)}--from gemeinde --force"
    else:
        return
    reason = (f"{path} holds municipal keys of 1 January 2022 (Schwedt/Oder, Pinnow), which the municipal and "
              f"RegioStaR tables of the census date do not know")
    if not found and actions["regiostar"] == "skip-disabled":
        log.warning(f"{reason}. They come from {cfg.resolved_path_100}, which no stage of this config writes")
        return
    raise ValueError(f"{reason}. Compute them again {repeat}")


def _extend_fit(cfg: Config, level: str) -> dict:
    from cleancensus.stages import extend_fit
    return extend_fit(cfg, level)


def _tenure_fit(cfg: Config) -> dict:
    from cleancensus.tenure import tenure_fit
    return tenure_fit(cfg)


def _vacancy_fit(cfg: Config) -> dict:
    from cleancensus.vacancy import vacancy_fit
    return vacancy_fit(cfg)


# stage -> the output files that carry its settings, and these settings as the config asks for them
_FITTED_OUTPUTS: dict[str, tuple[Callable[[Config], list[Path]], Callable[[Config], dict]]] = {
    "extend_1km": (lambda cfg: [cfg.out_1], lambda cfg: _extend_fit(cfg, "1km")),
    "extend_100m": (lambda cfg: [_final_100m_path(cfg)], lambda cfg: _extend_fit(cfg, "100m")),
    "tenure": (lambda cfg: [cfg.out_1, _final_100m_path(cfg)] if cfg.derived_tenure else [], _tenure_fit),
    "vacancy": (lambda cfg: [cfg.out_1, _final_100m_path(cfg)] if cfg.derived_vacancy else [], _vacancy_fit),
}


# The stages that write the 1 km file, which the national and the subset run of a tag share, and
# whether the 100 m file of a config already holds the values of the stage.
_WRITE_SHARED_1KM: dict[str, Callable[[Config], bool]] = {
    "extend_1km": lambda cfg: _final_100m_path(cfg).exists(),
    "tenure": _tenure_complete,
    "vacancy": _vacancy_complete,
}


def _without_columns(stage: str, path: Path, cfg: Config) -> bool:
    """Whether tenure or vacancy still has to add its columns to this output file."""
    if stage not in ("tenure", "vacancy"):
        return False
    from cleancensus import tenure, vacancy
    spec = {"tenure": tenure.SPEC, "vacancy": vacancy.SPEC}[stage]
    own = spec.parent_cat_cols if path == cfg.out_1 else spec.child_cat_cols
    return not set(own) & set(_columns_of(path))


def _check_output_fit(cfg: Config, actions: dict[str, str], force: bool = False,
                      unfinished: frozenset[tuple[str, str]] = frozenset()) -> None:
    """Refuse to build on, check or describe output files that were fitted with other settings.

    Also if only sanity runs: the manifest names the settings of the config. A run does not refit the
    1 km file under the 100 m file of the other mode either; with ``force`` it does, with a warning.
    ``unfinished``: (stage, file) that ``_check_forced_left`` has warned about. Without the columns of
    the stage such a file has no settings to compare.
    """
    from cleancensus.stages import UNKNOWN_IF_MISSING, read_fit

    def differing(path: Path, wanted: dict) -> dict[str, str]:
        """The stored settings that the config does not ask for. It asks for nothing where it has None."""
        with _naming(path):
            stored = read_fit(path)
        return {k: json.dumps(stored.get(k, False)) for k, v in wanted.items()
                if v is not None and stored.get(k, False) != v and (k in stored or k not in UNKNOWN_IF_MISSING)}

    def warn_if_unknown(path: Path, wanted: dict) -> None:
        with _naming(path):
            stored = read_fit(path)
        unknown = [k for k in UNKNOWN_IF_MISSING if wanted.get(k) is not None and k not in stored]
        if unknown:
            log.warning(f"{path} does not name its {', '.join(unknown)}, because it was written before they were "
                        f"stored. They are not compared with the config")

    def both_sides(differ: dict[str, str], wanted: dict) -> str:
        return ", ".join(f"{k} is {v} in the file and {json.dumps(wanted[k])} in the config"
                         for k, v in differ.items())

    def keep(differ: dict[str, str], text: str) -> str:
        """The way out by the config, or nothing if the file does not say what to set (null)."""
        sections = {"[harmonize]": [f"{k} = {v}" for k, v in differ.items() if k != "ars_prefixes"],
                    "[scope]": [f"{k} = {v}" for k, v in differ.items() if k == "ars_prefixes"]}
        settings = " and ".join(f"{name} {', '.join(lines)}" for name, lines in sections.items() if lines)
        return "" if "null" in differ.values() else f"{text} {settings}"

    def only_if_forced(stage: str) -> bool:
        """Whether tenure or vacancy has to run again, but counts as finished: its columns are in the 100 m file."""
        files, settings = _FITTED_OUTPUTS[stage]
        return _WRITE_SHARED_1KM[stage](cfg) and any(differing(p, settings(cfg)) for p in files(cfg) if p.exists())

    for stage, (files, settings) in _FITTED_OUTPUTS.items():
        if stage not in actions:
            continue
        wanted = settings(cfg)
        if actions[stage] != "run":
            for path in files(cfg):
                if not path.exists():
                    continue
                warn_if_unknown(path, wanted)
                differ = differing(path, wanted)
                if not differ:
                    continue
                again = [stage]
                if stage in ("tenure", "vacancy"):
                    # They put their columns into the finished files. Tenure comes first if it has to run too.
                    start = "tenure" if actions.get("tenure") == "run" else stage
                elif (cfg.mode == "national" and differ.keys() & {"fill_hidden_cells", "shared_household_groups"}
                        and any(cfg.stages.get(s.split("_")[0]) for s in _TOPICS8_SOURCE)):
                    # topics8 holds the values of these rules, too. A subset run cannot repeat it and no stage writes
                    # prepared inputs: there --from extend leads to _check_household_fit, which names the old table.
                    start, again = "topics8", ["ages_1km", *_TOPICS8_SOURCE, stage]  # extend needs ages, too
                else:
                    # The region only concerns the 100 m file, which is fitted to the 1 km file
                    start = "extend_100m" if set(differ) == {"ars_prefixes"} and cfg.out_1.exists() else "extend"
                if _without_columns(stage, path, cfg):
                    if (stage, str(path)) in unfinished:
                        continue
                    # Vacancy comes after tenure, so a start there computes both.
                    force_it = " --force" if only_if_forced(stage) or only_if_forced("vacancy") else ""
                    raise ValueError(
                        f"{path} has no columns of the stage {stage} yet. Add them with --from {start}{force_it}, "
                        f"or do without them with [harmonize] derived_{stage} = false")
                raise ValueError(
                    f"{path} was fitted with other settings: {both_sides(differ, wanted)}. Compute it again "
                    f"{_switch_on(again, actions)}--from {start} --force{keep(differ, ', or keep it with')}")
        elif stage in _WRITE_SHARED_1KM:
            other = replace(cfg, mode="national" if cfg.mode == "subset" else "subset")
            path = _final_100m_path(other)
            with _naming(path):
                holds_values = _WRITE_SHARED_1KM[stage](other)
            if stage == "extend_1km":
                # The other file knows the settings of its own level. One that does not reach the 1 km file
                # (None, or missing like the region) does not matter here.
                wanted = {k: None if wanted.get(k) is None else v for k, v in _extend_fit(other, "100m").items()}
                if holds_values:
                    warn_if_unknown(path, wanted)
            differ = differing(path, wanted) if holds_values else {}
            if not differ:
                continue
            reason = (f"{path} shares the 1 km file {cfg.out_1.name} with this run, but was fitted with other "
                      f"settings: {both_sides(differ, wanted)}")
            if not force:
                raise ValueError(
                    f"{reason}. This run would change the 1 km file under it. Use another version_tag"
                    f"{keep(differ, ', keep the settings with')}, or start with --force and compute {path.name} "
                    f"again afterwards")
            log.warning(f"{reason}. This run changes the 1 km file: compute {path.name} again afterwards")


def _check_subset(cfg: Config, actions: dict[str, str]) -> None:
    """Refuse a subset run that would have to rebuild the shared 100 m tables.

    In subset mode topics8_100m writes a file of its own, so aggs would take over the old
    national one, and topics8_100m would never count as up to date.
    """
    if (actions.get("topics8_100m") == "run" and cfg.mode == "subset"
            and (_denoising(cfg) or actions.get("aggs") == "run")):
        first, = _outputs("topics8_100m", cfg)
        raise ValueError(f'the 100 m tables from {first} on are missing or outdated (or --force '
                         f'covers them), and a subset run cannot rebuild them. Run the config with '
                         f'mode = "national" first')


# --- interrupted --force runs ---
# A forced run writes down which files it is going to replace, and takes each one off the list
# when its stage has finished. What is still listed when no run is active is from before the
# forced run, although it exists, and must not count as finished.

def _forced_run_path(cfg: Config) -> Path:
    return cfg.work_dir / "forced_run.json"


def _forced_left(cfg: Config) -> set[tuple[str, str]]:
    path = _forced_run_path(cfg)
    return {(stage, file) for stage, file in json.loads(path.read_text("utf-8"))} if path.exists() else set()


def _save_forced_left(cfg: Config, left: set[tuple[str, str]]) -> None:
    path = _forced_run_path(cfg)
    if not left:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with replacing(path) as tmp:
        tmp.write_text(json.dumps(sorted(left), indent=1), encoding="utf-8")


def _forced_entries(name: str, cfg: Config) -> set[tuple[str, str]]:
    """(stage, file) for all files a stage writes, under the names it writes them to."""
    if name == "sanity" or name == "topics8_100m" and cfg.mode == "subset":
        return set()  # writes no file, or one that no stage reads
    if name == "extend_1km":
        files = [cfg.out_1]
    elif name == "extend_100m":
        files = [_final_100m_path(cfg)]
    elif name in ("tenure", "vacancy"):
        files = [cfg.out_1, _final_100m_path(cfg)]
    else:
        files = [cfg.work_dir / names.work(name.split("_")[0], level)
                 for level in _LEVELS_WRITTEN.get(name, ("100m",))]
    return {(name, str(f)) for f in files}


def _check_forced_left(cfg: Config, actions: dict[str, str], from_stage: str | None) -> frozenset[tuple[str, str]]:
    """Refuse a run on files that an interrupted --force run was to replace, unless it replaces them.

    ``--from sanity`` only gets a warning; the result is what it warns about, as (stage, file).
    """
    left = _forced_left(cfg)
    if not left:
        return frozenset()
    enabled = [name for name, a in actions.items() if a != "skip-disabled"]
    used = set().union(*(_forced_entries(name, cfg) for name in enabled))
    # The enabled raw stages also rest on the work files of all stages before them, switched off
    # or not; national and subset runs share these files.
    national = replace(cfg, mode="national")
    behind = {a for name in enabled if name in _RAW_STAGES for a in (name, *_ANCESTORS[name])}
    left &= used.union(*(_forced_entries(name, national) for name in behind))
    replaced = set().union(*(_forced_entries(name, cfg) for name, a in actions.items() if a == "run"))
    if left <= replaced:
        return frozenset()

    old = [name for name in STAGE_NAMES if any(name == stage for stage, _ in left)]
    # tenure and vacancy add columns to the files of extend, so they start from new ones
    start = "extend" if old[0] in ("tenure", "vacancy") else old[0]
    needs = [f"{key} = true" for key in dict.fromkeys(n.split("_")[0] for n in old if n not in enabled)]
    if cfg.mode == "subset" and STAGE_NAMES.index(old[0]) <= STAGE_NAMES.index("topics8_100m"):
        needs.append('mode = "national"')  # see _check_subset
    config = f" and a config with {', '.join(needs)}" if needs else ""
    message = (f"a --force run was interrupted, and the files of these stages are still from before it: "
               f"{', '.join(old)}. Compute them again with --from {start} --force{config}, or keep the old "
               f"files by deleting {_forced_run_path(cfg)}")
    if from_stage != "sanity":
        raise ValueError(message)
    log.warning(message)
    return frozenset(left)


def plan(cfg: Config, force: bool = False, from_stage: str | None = None,
         *, registry=None) -> list[dict]:
    """Return the resolved execution plan: one entry per stage with its action.

    action in {"run", "skip-disabled", "skip-cached", "planned"}.
    """
    if getattr(cfg, "ab90_reference", None) is not None:
        from cleancensus.config import balances_residuals
        step = "residuals" if balances_residuals(cfg.version_tag) else "ab90"
        if from_stage not in (None, step) or registry is not None:
            raise ValueError(f"Start from the finished reference with --from {step}")
        return [
            dict(name=step, action="run", desc=f"Apply {step} to {cfg.ab90_reference}"),
            dict(name="sanity", action="run", desc="Check staged outputs against the reference"),
        ]
    registry = REGISTRY if registry is None else tuple(registry)
    stage_names = tuple(s.name for s in registry)
    if from_stage is not None:
        from_stage = _FROM_ALIASES.get(from_stage, from_stage)
        if from_stage not in stage_names:
            raise ValueError(f"--from: unknown stage {from_stage!r}; valid: {list(stage_names)}")
    from_idx = stage_names.index(from_stage) if from_stage else 0

    out = []
    actions: dict[str, str] = {}
    for i, s in enumerate(registry):
        if not s.enabled(cfg):
            action = "skip-disabled"
        elif i < from_idx:
            action = "skip-cached"  # before the --from window: treated as already done
        elif not s.implemented:
            action = "planned"
        elif not force and s.is_complete(cfg) and not _outdated(s.name, cfg, actions):
            action = "skip-cached"
        else:
            action = "run"
        actions[s.name] = action
        out.append({"name": s.name, "desc": s.desc, "action": action, "deps": s.deps})
    _check_denoised_input(cfg, actions)
    _check_subset(cfg, actions)
    # Before the checks of the fit: after an interruption the tables can be of two fits, and this
    # message starts at the first table that is old, without a hint to change the config.
    unfinished = _check_forced_left(cfg, actions, from_stage) if registry is REGISTRY else frozenset()
    _check_age_fit(cfg, actions)
    _check_municipal_keys(cfg, actions)  # before the births: its command covers theirs
    _check_birth_fit(cfg, actions)
    _check_household_fit(cfg, actions)
    _check_output_fit(cfg, actions, force, unfinished)
    return out


def command_from(cfg: Config, *starts: str) -> str:
    """The way to compute output columns again: the first start that ``plan`` accepts, else what ``plan`` says.

    From extend on, extend itself has to run, so the command names the switch if it is off."""
    for start in starts:
        switched = replace(cfg, stages={**cfg.stages, "extend": True}) if start == "extend" else cfg
        try:
            plan(switched, force=True, from_stage=start)
        except ValueError as exc:
            refusal = str(exc)
        else:
            off = {"extend_1km": "skip-disabled"} if switched.stages != cfg.stages else {}
            return f"Compute them {_switch_on(['extend_1km'], off)}--from {start} --force"
    return refusal


# --- scheduler seams (small functions, so tests can verify each guarantee) ---------

_MAX_PARALLEL: int | None = None   # cap on concurrently running stages (None = no cap)


def _ready_stages(pending, done, ancestors, runnable) -> list[str]:
    """Pending stages whose enabled-and-scheduled ancestors have all finished.

    Uses the transitive closure, so a stage behind a disabled or cached stage still
    waits for whatever runs before that one.
    """
    return [n for n in pending if (ancestors[n] & runnable) <= done]


def _mp_context():
    import multiprocessing as mp

    return mp.get_context("forkserver" if "forkserver" in mp.get_all_start_methods() else "spawn")


def _log_level_for_children() -> str | None:
    root = logging.getLogger("cleancensus")
    if not root.handlers:
        return None
    return logging.getLevelName(root.getEffectiveLevel())


def _child_main(run, cfg, log_level, conn) -> None:
    """Entry point of a stage process: run the stage and report the result or error."""
    import pickle
    import traceback

    # Concurrent stages share the terminal: plain progress lines, no in-place bars.
    os.environ["CLEANCENSUS_COLOR"] = "none"
    if log_level is not None:
        from cleancensus.logsetup import setup_logging
        setup_logging(log_level)
    try:
        result = run(cfg)
        conn.send(("ok", result))
    except BaseException as exc:  # noqa: BLE001 - reported to and re-raised by the parent
        tb = traceback.format_exc()
        try:
            blob = pickle.dumps(exc)
        except Exception:  # noqa: BLE001
            blob = None
        conn.send(("err", (blob, tb)))
    finally:
        conn.close()


class _StageProcess:
    """One stage running in its own (non-daemon) process."""

    def __init__(self, name: str, run, cfg) -> None:
        ctx = _mp_context()
        self.name = name
        self._recv, send = ctx.Pipe(duplex=False)
        self.proc = ctx.Process(target=_child_main, name=f"cleancensus:{name}",
                                args=(run, cfg, _log_level_for_children(), send))
        self.proc.start()
        send.close()
        # Wake up when the result pipe is readable OR the process has exited. A result
        # larger than the pipe buffer (e.g. a long traceback) keeps the child blocked in
        # send() until the parent reads it, so its exit alone would never come.
        self.waitables = (self._recv, self.proc.sentinel)
        self.started = time.perf_counter()

    @property
    def pid(self) -> int | None:
        return self.proc.pid

    def collect(self):
        """Read the result (or EOF), then reap the process. Called once per stage.

        The pipe is drained before ``join()``: the child can only exit after the parent
        has read the whole message."""
        msg = None
        try:
            if self._recv.poll():
                msg = self._recv.recv()
        except (EOFError, OSError):
            msg = None
        self.proc.join()
        self._recv.close()
        if msg is None:
            return ("err", (None, f"stage process exited with code {self.proc.exitcode} "
                                  f"without reporting a result"))
        return msg

    def terminate(self) -> None:
        if self.proc.is_alive():
            self.proc.terminate()
        self.proc.join()


def _start_stage_process(name: str, run, cfg):
    return _StageProcess(name, run, cfg)


def _wait_any(running: dict) -> list[str]:
    """Names of running stages with a readable result pipe or an exited process.

    Each name appears once, even when both of its waitables are ready."""
    from multiprocessing.connection import wait

    by_waitable = {w: n for n, h in running.items() for w in h.waitables}
    return list(dict.fromkeys(by_waitable[w] for w in wait(list(by_waitable))))


def _decode_result(name: str, msg):
    """('ok', result) -> result; ('err', ...) -> raise the stage's exception."""
    status, payload = msg
    if status == "ok":
        return payload
    import pickle

    blob, tb = payload
    exc = None
    if blob is not None:
        try:
            exc = pickle.loads(blob)
        except Exception:  # noqa: BLE001
            exc = None
    if not isinstance(exc, BaseException):
        exc = RuntimeError(f"stage {name!r} failed")
    exc.add_note(f"in stage {name!r} (stage process):\n{tb}")
    raise exc


def _on_stage_failure(name: str, running: dict) -> None:
    """Called when a stage failed while others still run: let them finish.

    Running stages are never killed: their finished output is the cache of the next run.
    """
    if running:
        log.warning("stage %s failed; waiting for running stage(s) %s to finish before "
                    "aborting (no new stages are started)", name, ", ".join(running))


def _parallel_peers(name: str, running, ready) -> list[str]:
    """Other stages running alongside ``name`` (each listed once)."""
    return [n for n in dict.fromkeys([*running, *ready]) if n != name]


def _eta(pending, running, ancestors, prev_timings, order) -> str:
    """Remaining time along the longest dependency path, from previous stage timings."""
    remaining = [n for n in order if n in pending or n in running]
    if not remaining:
        return "n/a"
    if any(prev_timings.get(n) is None for n in remaining):
        return "n/a (some stages have no prior timing)"
    now = time.perf_counter()
    finish: dict[str, float] = {}
    for n in remaining:
        dur = prev_timings[n]
        if n in running:
            dur = max(dur - (now - running[n].started), 0.0)
        start = max([finish[d] for d in ancestors[n] if d in finish] or [0.0])
        finish[n] = start + dur
    from cleancensus.progress import format_duration

    return f"~{format_duration(max(finish.values()))}"


# The stage that writes each input table of extend; if it is off, extend reads that table
# from inputs_dir (Config.resolved_path_*).
_EXTEND_INPUTS = {"ages": "10 km", "topics8": "1 km", "regiostar": "100 m"}


def check_extend_inputs(cfg: Config) -> None:
    """Refuse [stages] with which extend would mix new tables with old prepared ones."""
    on = [s for s, enabled in cfg.stages.items() if enabled and s != "extend"]
    off = [s for s in _EXTEND_INPUTS if s not in on]
    if cfg.stages.get("extend") and on and off:
        raise ValueError(
            f"[stages] with {', '.join(on)} on and {', '.join(off)} off, extend would read the "
            f"{', '.join(_EXTEND_INPUTS[s] for s in off)} table from {cfg.inputs_dir}, which the "
            f"stages before it do not write. Either switch on {', '.join(off)} (finished stages "
            f"are not run again) or set extend = false")


def run_pipeline(cfg: Config, force: bool = False, from_stage: str | None = None,
                 *, registry=None):
    """Execute the enabled stages along their dependencies. Returns (timings, sanity_failures).

    Raises ValueError if extend would mix new and old input tables, and NotImplementedError
    if a config enables a not-yet-implemented stage; a stage's exception is re-raised after
    any concurrently running stages have finished.
    """
    from cleancensus.progress import format_duration, load_stage_timings, save_stage_timings

    if getattr(cfg, "ab90_reference", None) is not None:
        from cleancensus.ab90_release import build
        plan(cfg, force=force, from_stage=from_stage, registry=registry)
        return build(cfg, force=force), 0

    if registry is None:
        check_extend_inputs(cfg)
    registry = REGISTRY if registry is None else tuple(registry)
    ancestors = _ANCESTORS if registry is REGISTRY else _ancestors(registry)
    steps = plan(cfg, force=force, from_stage=from_stage, registry=registry)
    by_name = {s.name: s for s in registry}
    order = [s.name for s in registry]

    timings: dict[str, float] = {}
    sanity_failures = 0

    # Load previous per-stage timings for ETA estimation
    timings_path = cfg.outputs_dir / ".stage_timings.json"
    try:
        cfg.outputs_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    prev_timings = load_stage_timings(timings_path)

    for step in steps:
        if step["action"] not in ("run", "planned"):
            log.info("%-10s %s", step["name"], step["action"])

    pending = [s["name"] for s in steps if s["action"] in ("run", "planned")]
    runnable = frozenset(pending)
    planned = {s["name"] for s in steps if s["action"] == "planned"}
    N = len(pending)
    k = 0

    # Written before the first stage and shortened with each finished one, so that the next run
    # knows after an interruption which files are still those from before the forced run.
    left = _forced_left(cfg) if registry is REGISTRY else set()
    if force and registry is REGISTRY:
        left = left.union(*(_forced_entries(n, cfg) for n in pending))
        _save_forced_left(cfg, left)
    done: set[str] = set()
    running: dict = {}
    error: BaseException | None = None
    pipeline_t0 = time.perf_counter()

    def _finished(name: str, result, dur: float) -> None:
        nonlocal sanity_failures
        timings[name] = round(dur, 1)
        done.add(name)
        if left and left & _forced_entries(name, cfg):
            left.difference_update(_forced_entries(name, cfg))
            _save_forced_left(cfg, left)
        if name == "sanity" and isinstance(result, int):
            sanity_failures = result
        log.info(
            "%-10s done in %s  ·  elapsed %s  ·  ETA %s",
            name, format_duration(timings[name]),
            format_duration(time.perf_counter() - pipeline_t0),
            _eta(pending, running, ancestors, prev_timings, order),
        )

    def _banner(name: str, parallel_with=()) -> None:
        nonlocal k
        k += 1
        prev = prev_timings.get(name)
        prev_str = f"~{format_duration(prev)}" if prev is not None else "n/a"
        extra = f"parallel with {', '.join(parallel_with)}; " if parallel_with else ""
        log.info("══ stage %d/%d · %s ══  (%slast run: %s)", k, N, name, extra, prev_str)

    try:
        while pending or running:
            ready = [] if error is not None else _ready_stages(pending, done, ancestors, runnable)
            for name in [n for n in ready if n in planned]:
                by_name[name].run(cfg)  # raises NotImplementedError
            if _MAX_PARALLEL is not None:
                ready = ready[:max(0, _MAX_PARALLEL - len(running))]

            if len(ready) == 1 and not running:
                name = ready[0]
                pending.remove(name)
                _banner(name)
                t0 = time.perf_counter()
                result = by_name[name].run(cfg)  # in-process, as a sequential runner would
                _finished(name, result, time.perf_counter() - t0)
                continue

            for name in ready:
                pending.remove(name)
                _banner(name, parallel_with=_parallel_peers(name, running, ready))
                running[name] = _start_stage_process(name, by_name[name].run, cfg)

            if not running:
                if pending and error is None:
                    raise RuntimeError(f"no runnable stage among {pending} (dependency deadlock)")
                break

            for name in _wait_any(running):
                handle = running.pop(name)
                msg = handle.collect()
                try:
                    result = _decode_result(name, msg)
                except BaseException as exc:  # noqa: BLE001 - re-raised below
                    log.error("stage %s failed: %s", name, exc)
                    if error is None:
                        error = exc
                    _on_stage_failure(name, running)
                    continue
                _finished(name, result, time.perf_counter() - handle.started)
    except BaseException:
        # Interrupted (e.g. Ctrl-C) or failed in-process: do not leave stage processes behind.
        for handle in running.values():
            handle.terminate()
        raise

    if error is not None:
        raise error

    # Persist updated timings (merge: only overwrite stages that ran)
    save_stage_timings(timings_path, timings)
    return timings, sanity_failures
