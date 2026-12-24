"""Fake pipeline stages for scheduler tests (module-level, so stage processes can import them).

Each fake stage records ``<name>.start`` / ``<name>.end`` (wall time and PID) in
``cfg.dir`` and can sleep, fail (optionally with a message of ``big`` extra bytes), exit
without reporting (``exit``: exit code), return a value, wait at a two-party barrier
for a partner stage (which only succeeds if both stages really run at the same time), or
stay open until a later stage has been launched, at most some seconds (``hold``: stage, seconds).
``record_launches`` notes the moment at which the scheduler launches a stage process
(``<name>.launch``): the process itself can take many seconds to start on a busy machine.
"""
from __future__ import annotations

import functools
import os
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class FakeCfg:
    dir: str
    behaviour: dict = field(default_factory=dict)
    mode: str = "national"

    @property
    def outputs_dir(self) -> Path:
        return Path(self.dir) / "outputs"


def fake_stage(name: str, cfg: FakeCfg):
    d = Path(cfg.dir)
    (d / f"{name}.start").write_text(f"{time.time()!r} {os.getpid()}")
    beh = cfg.behaviour.get(name, {})
    if "barrier" in beh:
        (d / f"{name}.arrived").touch()
        partner = beh["barrier"]
        deadline = time.time() + beh.get("timeout", 20.0)
        while not (d / f"{partner}.arrived").exists():
            if time.time() > deadline:
                raise TimeoutError(f"{name}: partner {partner} never arrived "
                                   f"(the two stages did not run concurrently)")
            time.sleep(0.02)
    if "hold" in beh:
        later, seconds = beh["hold"]
        deadline = time.time() + seconds
        while not any((d / f"{later}.{kind}").exists() for kind in ("launch", "start")) and time.time() < deadline:
            time.sleep(0.02)
    if "sleep" in beh:
        time.sleep(beh["sleep"])
    if "exit" in beh:
        os._exit(beh["exit"])
    if beh.get("fail"):
        raise ValueError(f"{name} failed on purpose" + "x" * beh.get("big", 0))
    (d / f"{name}.end").write_text(f"{time.time()!r} {os.getpid()}")
    return beh.get("result")


def record_launches(start_stage_process):
    """``pipeline._start_stage_process`` that writes ``<name>.launch`` first, in the parent."""
    def launch(name, run, cfg):
        (Path(cfg.dir) / f"{name}.launch").write_text(f"{time.time()!r} {os.getpid()}")
        return start_stage_process(name, run, cfg)
    return launch


def make_registry(spec):
    """spec: iterable of (name, deps) or (name, deps, enabled)."""
    from cleancensus.pipeline import Stage

    out = []
    for item in spec:
        name, deps = item[0], tuple(item[1])
        enabled = item[2] if len(item) > 2 else True
        out.append(Stage(name, f"fake {name}", lambda cfg, e=enabled: e,
                         functools.partial(fake_stage, name), lambda cfg: False,
                         True, deps))
    return tuple(out)


def record(cfg: FakeCfg, name: str, kind: str):
    """(time, pid) of a stage's launch/start/end, or None if it never got there."""
    p = Path(cfg.dir) / f"{name}.{kind}"
    if not p.exists():
        return None
    t, pid = p.read_text().split()
    return float(t), int(pid)
