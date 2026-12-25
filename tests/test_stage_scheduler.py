"""The dependency scheduler in pipeline.run_pipeline: each guarantee is checked by a
scenario that returns its violations (empty = guarantee holds). Every scenario is also
run against a mutant scheduler that breaks exactly that guarantee, and must then report
a violation - so these tests cannot pass by accident.
"""
from __future__ import annotations

import functools
import multiprocessing
import os
import threading
from multiprocessing import Pipe

import pytest

import cleancensus.pipeline as pl
from tests._fake_stages import FakeCfg, fake_stage, make_registry, record, record_launches


def _run(tmp_path, spec, behaviour, **kw):
    cfg = FakeCfg(dir=str(tmp_path), behaviour=behaviour)
    return cfg, pl.run_pipeline(cfg, registry=make_registry(spec), **kw)


# ------------------------------------------------------------------ scenarios

ORDER_SPEC = [("R", ()), ("A", ("R",)), ("B", ("R",)), ("C", ("A",)), ("D", ("B", "C"))]


def scenario_order(tmp_path, hold=1.0) -> list[str]:
    """Every stage starts only after all of its dependencies have ended.

    A stays open for ``hold`` seconds, or until C, which depends on it, has been launched. What
    counts is the launch by the scheduler, not when the new process gets going."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pl, "_start_stage_process", record_launches(pl._start_stage_process))
        cfg, _ = _run(tmp_path, ORDER_SPEC, {"A": {"hold": ("C", hold)}, "B": {"sleep": 0.2}})
    anc = pl._ancestors(make_registry(ORDER_SPEC))
    bad = []
    for name, _deps in ORDER_SPEC:
        if record(cfg, name, "start") is None:
            bad.append(f"{name} never ran")
            continue
        start = record(cfg, name, "launch") or record(cfg, name, "start")  # no launch: ran in-process
        for dep in anc[name]:
            end = record(cfg, dep, "end")
            if end is None or start[0] < end[0]:
                bad.append(f"{name} started before {dep} ended")
    return bad


CONC_SPEC = [("R", ()), ("A", ("R",)), ("B", ("R",))]


def scenario_concurrency(tmp_path, timeout=20.0) -> list[str]:
    """Independent ready stages run at the same time, each in its own process; a stage
    that is the only runnable one runs in-process."""
    beh = {"A": {"barrier": "B", "timeout": timeout}, "B": {"barrier": "A", "timeout": timeout}}
    try:
        cfg, _ = _run(tmp_path, CONC_SPEC, beh)
    except TimeoutError as exc:
        return [f"not concurrent: {exc}"]
    me = os.getpid()
    pid = {n: record(cfg, n, "start")[1] for n in ("R", "A", "B")}
    bad = []
    if pid["R"] != me:
        bad.append("the only runnable stage did not run in-process")
    if pid["A"] == me or pid["B"] == me or pid["A"] == pid["B"]:
        bad.append(f"concurrent stages share a process: {pid}")
    return bad


FAIL_SPEC = [("R", ()), ("F", ("R",)), ("L", ("R",)), ("D", ("F",)), ("E", ("L",))]


def scenario_failure(tmp_path) -> list[str]:
    """A failing stage: the error is re-raised, running siblings finish (never killed),
    no new stage starts afterwards."""
    beh = {"F": {"fail": True, "sleep": 0.3}, "L": {"sleep": 2.0}}
    cfg = FakeCfg(dir=str(tmp_path), behaviour=beh)
    try:
        pl.run_pipeline(cfg, registry=make_registry(FAIL_SPEC))
    except ValueError as exc:
        bad = [] if "F failed on purpose" in str(exc) else [f"wrong error: {exc}"]
        if not any("in stage 'F'" in n for n in getattr(exc, "__notes__", [])):
            bad.append("error does not name the failing stage")
    else:
        return ["failure was not re-raised"]
    if record(cfg, "L", "end") is None:
        bad.append("running sibling L was killed")
    for n in ("D", "E"):
        if record(cfg, n, "start") is not None:
            bad.append(f"{n} was started after the failure")
    return bad


DISABLED_SPEC = [("R", ()), ("A", ("R",)), ("X", ("R",)), ("B", ("A",), False), ("C", ("B",))]


def scenario_disabled_intermediate(tmp_path) -> list[str]:
    """C depends on A only through the disabled stage B: it must still wait for A."""
    cfg, _ = _run(tmp_path, DISABLED_SPEC, {"A": {"sleep": 1.5}})
    c_start, a_end = record(cfg, "C", "start"), record(cfg, "A", "end")
    if record(cfg, "B", "start") is not None:
        return ["disabled stage B ran"]
    if c_start is None or a_end is None or c_start[0] < a_end[0]:
        return ["C started before A ended (dependency through disabled B ignored)"]
    return []


RESULT_SPEC = [("R", ()), ("X", ("R",)), ("sanity", ("R",))]


def scenario_child_result(tmp_path) -> list[str]:
    """The sanity failure count comes back from a stage process."""
    _, (timings, failures) = _run(tmp_path, RESULT_SPEC,
                                  {"X": {"sleep": 0.3}, "sanity": {"result": 3}})
    bad = [] if failures == 3 else [f"sanity failures {failures} != 3"]
    if set(timings) != {"R", "X", "sanity"}:
        bad.append(f"timings incomplete: {timings}")
    return bad


BIG_SPEC = [("R", ()), ("F", ("R",)), ("L", ("R",)), ("D", ("F",))]
BIG = 1 << 20   # 1 MiB: far more than a pipe buffer (64 KiB on Linux)


def scenario_large_exception(tmp_path, timeout=60.0) -> list[str]:
    """A stage process fails with a 1 MiB exception while a sibling still runs. The child
    blocks in send() until the parent reads the pipe, so the scheduler must drain the
    result before it waits for the exit. The error is re-raised in full, the sibling
    finishes, and the dependent stage never starts. Bounded by ``timeout``."""
    beh = {"F": {"fail": True, "big": BIG, "sleep": 0.2}, "L": {"sleep": 1.5}}
    cfg = FakeCfg(dir=str(tmp_path), behaviour=beh)
    box: dict = {}

    def target():
        try:
            pl.run_pipeline(cfg, registry=make_registry(BIG_SPEC))
            box["exc"] = None
        except BaseException as exc:  # noqa: BLE001 - inspected below
            box["exc"] = exc

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        for child in multiprocessing.active_children():
            child.terminate()
        t.join(10.0)
        return [f"scheduler blocked for {timeout:.0f} s on a stage with a 1 MiB exception"]
    exc = box["exc"]
    if exc is None:
        return ["failure was not re-raised"]
    bad = []
    if not isinstance(exc, ValueError) or len(str(exc)) < BIG:
        bad.append(f"wrong or truncated error: {type(exc).__name__}, {len(str(exc))} chars")
    if not any("in stage 'F'" in n for n in getattr(exc, "__notes__", [])):
        bad.append("error does not name the failing stage")
    if record(cfg, "L", "end") is None:
        bad.append("running sibling L was killed")
    if record(cfg, "D", "start") is not None:
        bad.append("dependent stage D was started after the failure")
    return bad


SCENARIOS = {
    "order": scenario_order,
    "concurrency": scenario_concurrency,
    "failure": scenario_failure,
    "disabled_intermediate": scenario_disabled_intermediate,
    "child_result": scenario_child_result,
    "large_exception": scenario_large_exception,
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_scheduler_guarantee_holds(tmp_path, name):
    assert SCENARIOS[name](tmp_path) == []


# ------------------------------------------------------------------ mutants

class _ThreadHandle:
    """A 'stage process' that is really a thread of the parent (GIL-bound)."""

    def __init__(self, name, run, cfg):
        import time

        self.name = name
        self._recv, send = Pipe(duplex=False)

        def body():
            try:
                send.send(("ok", run(cfg)))
            except BaseException as exc:  # noqa: BLE001
                import pickle
                send.send(("err", (pickle.dumps(exc), "")))

        self._t = threading.Thread(target=body, daemon=True)
        self._t.start()
        self.waitables = (self._recv,)
        self.started = time.perf_counter()

    def collect(self):
        msg = self._recv.recv()
        self._t.join()
        return msg

    def terminate(self):
        pass


def _ready_ignoring_deps(pending, done, ancestors, runnable):
    return list(pending)


def _ready_direct_deps_only(pending, done, ancestors, runnable):
    direct = {s.name: set(s.deps) for s in make_registry(DISABLED_SPEC)}
    return [n for n in pending if (direct.get(n, set()) & runnable) <= done]


def _kill_siblings(name, running):
    for h in running.values():
        h.terminate()


def _drop_result(name, msg):
    if msg[0] == "ok":
        return None
    return MUT_ORIG["_decode_result"](name, msg)


def _wait_for_exit_only(running):
    """The Round 1 scheduler: wait for a process exit before reading its result pipe."""
    from multiprocessing.connection import wait

    by_sentinel = {h.proc.sentinel: n for n, h in running.items()}
    return [by_sentinel[w] for w in wait(list(by_sentinel))]


MUT_ORIG = {}

# mutant: (attribute, replacement, scenario that must catch it, scenario kwargs)
MUTANTS = {
    "dependencies_ignored": ("_ready_stages", _ready_ignoring_deps, "order",
                             {"hold": 60.0}),
    "serial_scheduler": ("_MAX_PARALLEL", 1, "concurrency", {"timeout": 3.0}),
    "threads_instead_of_processes": ("_start_stage_process", _ThreadHandle, "concurrency", {}),
    "siblings_killed_on_failure": ("_on_stage_failure", _kill_siblings, "failure", {}),
    "direct_dependencies_only": ("_ready_stages", _ready_direct_deps_only,
                                 "disabled_intermediate", {}),
    "stage_result_dropped": ("_decode_result", _drop_result, "child_result", {}),
    "result_read_after_exit": ("_wait_any", _wait_for_exit_only, "large_exception",
                               {"timeout": 8.0}),
}


@pytest.mark.parametrize("name", list(MUTANTS))
def test_mutant_scheduler_is_caught(tmp_path, monkeypatch, name):
    attr, replacement, scenario, kw = MUTANTS[name]
    monkeypatch.setitem(MUT_ORIG, attr, getattr(pl, attr))
    monkeypatch.setattr(pl, attr, replacement)
    try:
        violations = SCENARIOS[scenario](tmp_path, **kw)
    except Exception as exc:  # noqa: BLE001 - a crash also exposes the mutant
        violations = [f"crashed: {exc!r}"]
    assert violations, f"mutant {name} was not detected by scenario {scenario}"


def test_wait_any_reports_each_finished_stage_once(tmp_path):
    """After a normal exit both the result pipe and the exit sentinel are ready: the
    stage must be reported (and later collected) once."""
    from multiprocessing.connection import wait

    cfg = FakeCfg(dir=str(tmp_path))
    handle = pl._start_stage_process("A", functools.partial(fake_stage, "A"), cfg)
    # Wait for the exit without reaping the child: join() would consume the exit
    # status from the sentinel (forkserver), after which its readiness is not defined.
    assert wait([handle.proc.sentinel], timeout=30.0), "stage process did not exit"
    assert len(wait(list(handle.waitables), timeout=5.0)) == 2   # result + exit
    assert pl._wait_any({"A": handle}) == ["A"]
    assert pl._decode_result("A", handle.collect()) is None


def test_stage_process_exit_without_result_is_an_error(tmp_path):
    """EOF on the result pipe (the process died without reporting) fails the run."""
    spec = [("R", ()), ("K", ("R",)), ("L", ("R",))]
    cfg = FakeCfg(dir=str(tmp_path), behaviour={"K": {"exit": 3}, "L": {"sleep": 0.5}})
    with pytest.raises(RuntimeError, match="exited with code 3 without reporting a result"):
        pl.run_pipeline(cfg, registry=make_registry(spec))
    assert record(cfg, "L", "end") is not None


# ------------------------------------------------------------------ the real registry

def test_registry_order_is_topological_and_deps_exist():
    pl._ancestors(pl.REGISTRY)  # raises otherwise
    bad = make_registry([("A", ("B",)), ("B", ())])
    with pytest.raises(ValueError, match="not topological"):
        pl._ancestors(bad)
    with pytest.raises(ValueError, match="unknown stage"):
        pl._ancestors(make_registry([("A", ("nope",))]))


def test_real_dependency_graph():
    deps = {s.name: set(s.deps) for s in pl.REGISTRY}
    assert deps == {
        "merge": set(), "denoise": {"merge"}, "totals": {"merge"}, "ages_1km": {"totals"},
        "ages_100m": {"ages_1km", "denoise"}, "gemeinde": {"ages_100m"},
        "topics8_1km": {"ages_1km"}, "gender": {"gemeinde"},
        "topics8_100m": {"gender", "topics8_1km", "denoise"}, "aggs": {"topics8_100m"},
        "regiostar": {"aggs"}, "extend_1km": {"ages_1km", "topics8_1km"},
        "extend_100m": {"extend_1km", "regiostar", "denoise"}, "tenure": {"extend_100m"},
        "vacancy": {"tenure"}, "sanity": {"vacancy"},
    }
    anc = pl._ANCESTORS
    # the point of the split: the 1km work does not wait for the 100m chain
    for n in ("topics8_1km", "extend_1km"):
        assert "ages_100m" not in anc[n] and "regiostar" not in anc[n]
    assert anc["sanity"] == frozenset(set(deps) - {"sanity"})


def test_from_aliases_and_split_stages(tmp_path):
    from cleancensus.config import load_config

    p = tmp_path / "config.toml"
    p.write_text("[stages]\nages = true\ntopics8 = true\nextend = true\n")
    cfg = load_config(p)

    def first_run(**kw):
        return next(s["name"] for s in pl.plan(cfg, **kw) if s["action"] == "run")

    assert first_run(from_stage="ages") == "ages_1km"
    assert first_run(from_stage="extend") == "extend_1km"
    assert first_run(from_stage="topics8") == "topics8_1km"
    assert first_run(from_stage="ages_100m") == "ages_100m"
    acts = {s["name"]: s["action"] for s in pl.plan(cfg)}
    assert acts["ages_1km"] == acts["ages_100m"] == "run"
    assert acts["extend_1km"] == acts["extend_100m"] == "run"


def test_timings_saved_on_success_only(tmp_path):
    cfg, (timings, _) = _run(tmp_path, CONC_SPEC, {})
    from cleancensus.progress import load_stage_timings

    assert set(load_stage_timings(cfg.outputs_dir / ".stage_timings.json")) == {"R", "A", "B"}
    t2 = tmp_path / "second"
    t2.mkdir()
    cfg2 = FakeCfg(dir=str(t2), behaviour={"A": {"fail": True}})
    with pytest.raises(ValueError):
        pl.run_pipeline(cfg2, registry=make_registry(CONC_SPEC))
    assert not (cfg2.outputs_dir / ".stage_timings.json").exists()


def test_parallel_peers_listed_once():
    # a stage that is both running and in the ready list must appear once in the banner
    assert pl._parallel_peers("topics8_1km", {"ages_100m": object()},
                              ["ages_100m", "topics8_1km"]) == ["ages_100m"]
    assert pl._parallel_peers("A", {}, ["A", "B", "C"]) == ["B", "C"]


# R1-05: --from uses the registry index. Splitting stages must not change what an
# existing restart command means: on bab5899 the window of `--from X` is X and every
# stage after it in this order.
BAB5899_ORDER = ("merge", "totals", "ages", "gemeinde", "gender", "topics8", "aggs",
                 "regiostar", "extend", "tenure", "vacancy", "sanity")
SPLIT = {"ages": ("ages_1km", "ages_100m"), "topics8": ("topics8_1km", "topics8_100m"),
         "extend": ("extend_1km", "extend_100m")}


def _full_cfg(tmp_path):
    from cleancensus.config import PRODUCER_STAGES, load_config

    p = tmp_path / "config.toml"
    p.write_text(
        "[harmonize]\ntopics = \"all\"\nderived_tenure = true\nderived_vacancy = true\n"
        "[run]\nsanity = \"fail\"\n[denoise]\nenabled = false\n[stages]\n"
        + "".join(f"{s} = true\n" for s in PRODUCER_STAGES)
    )
    return load_config(p)


def _window(old_from: str) -> tuple[set, set]:
    i = BAB5899_ORDER.index(old_from)
    split = lambda names: {n for o in names for n in SPLIT.get(o, (o,))}  # noqa: E731
    return split(BAB5899_ORDER[i:]), split(BAB5899_ORDER[:i])


@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize("old_from", BAB5899_ORDER)
def test_restart_window_matches_bab5899(tmp_path, old_from, force):
    """No artifacts exist: every stage in the window runs, every stage before it is
    skipped, exactly as on bab5899 (with split stages expanded)."""
    acts = {s["name"]: s["action"] for s in pl.plan(_full_cfg(tmp_path), force=force,
                                                     from_stage=old_from)}
    run, skipped = _window(old_from)
    assert {n for n, a in acts.items() if a == "run"} == run
    assert {n for n, a in acts.items() if a == "skip-cached"} == skipped


def test_from_gender_and_from_topics8_force_windows(tmp_path):
    """The two restart commands from the review, spelled out."""
    cfg = _full_cfg(tmp_path)
    gender = {s["name"]: s["action"] for s in pl.plan(cfg, from_stage="gender")}
    assert [n for n, a in gender.items() if a == "skip-cached"] == [
        "merge", "totals", "ages_1km", "ages_100m", "gemeinde"]
    assert gender["topics8_1km"] == "run"          # needed by topics8_100m
    topics = {s["name"]: s["action"] for s in pl.plan(cfg, force=True, from_stage="topics8")}
    assert [n for n, a in topics.items() if a == "skip-cached"] == [
        "merge", "totals", "ages_1km", "ages_100m", "gemeinde", "gender"]
    assert [n for n, a in topics.items() if a == "run"] == [
        "topics8_1km", "topics8_100m", "aggs", "regiostar", "extend_1km", "extend_100m",
        "tenure", "vacancy", "sanity"]
