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
  - denoise     : denoised age, household-size and household-total counts per 100m cell (optional)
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

denoise (optional, ``[denoise].enabled``, not ``[stages]``) reads the merged tables and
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
from dataclasses import dataclass, replace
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


def _check_subset(cfg: Config, actions: dict[str, str]) -> None:
    """Refuse a subset run that would have to rebuild the shared 100 m tables.

    In subset mode topics8_100m writes a file of its own, so aggs would take over the old
    national one, and topics8_100m would never count as up to date.
    """
    if (actions.get("topics8_100m") == "run" and cfg.mode == "subset"
            and (_denoising(cfg) or actions.get("aggs") == "run")):
        raise ValueError(f'the 100 m tables in {cfg.work_dir} are missing or outdated (or --force '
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


def _check_forced_left(cfg: Config, actions: dict[str, str], from_stage: str | None) -> None:
    """Refuse a run on files that an interrupted --force run was to replace, unless it replaces them."""
    left = _forced_left(cfg)
    if not left:
        return
    enabled = [name for name, a in actions.items() if a != "skip-disabled"]
    used = set().union(*(_forced_entries(name, cfg) for name in enabled))
    # The enabled raw stages also rest on the work files of all stages before them, switched off
    # or not; national and subset runs share these files.
    national = replace(cfg, mode="national")
    behind = {a for name in enabled if name in _RAW_STAGES for a in (name, *_ANCESTORS[name])}
    left &= used.union(*(_forced_entries(name, national) for name in behind))
    replaced = set().union(*(_forced_entries(name, cfg) for name, a in actions.items() if a == "run"))
    if left <= replaced:
        return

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
    if from_stage == "sanity":
        log.warning(message)
    else:
        raise ValueError(message)


def plan(cfg: Config, force: bool = False, from_stage: str | None = None,
         *, registry=None) -> list[dict]:
    """Return the resolved execution plan: one entry per stage with its action.

    action in {"run", "skip-disabled", "skip-cached", "planned"}.
    """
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
    if registry is REGISTRY:
        _check_forced_left(cfg, actions, from_stage)
    return out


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
