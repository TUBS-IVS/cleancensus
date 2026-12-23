"""Every worker-count selector honours the cgroup CPU quota (review R1-07).

parallel.usable_cpus() caps the affinity count by a cgroup quota. The ages downscale,
the Destatis ZIP readers and the z22 reader threads must start from the same number and
only then apply their own caps. CLEANCENSUS_MAX_WORKERS is a per-pool limit: each pool
may use that many workers, also when stages run at the same time.
"""
from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor

import pytest

import cleancensus.parallel as par
from cleancensus import ages_stage, destatis_csv, z22


def _machine(monkeypatch, cpus: int, quota: float | None):
    monkeypatch.delenv(par.ENV_MAX_WORKERS, raising=False)
    monkeypatch.setattr(os, "process_cpu_count", lambda: cpus, raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: cpus)
    monkeypatch.setattr(par, "_cgroup_cpu_limit", lambda: quota)


def _selectors() -> dict[str, int]:
    return {
        "shared": par.default_workers(),
        "ages": ages_stage._default_workers(),
        "destatis": destatis_csv._read_workers(22),
        "z22": z22._read_threads(),
    }


def test_quota_below_affinity_limits_every_pool(monkeypatch):
    _machine(monkeypatch, cpus=32, quota=2.0)          # the review's example
    assert par.usable_cpus() == 2
    assert _selectors() == {"shared": 1, "ages": 1, "destatis": 1, "z22": 1}


@pytest.mark.parametrize("quota,expected", [
    (7.5, {"shared": 6, "ages": 6, "destatis": 6, "z22": 6}),
    (None, {"shared": 30, "ages": 30, "destatis": destatis_csv._MAX_READ_WORKERS,
            "z22": z22._READ_THREADS}),
])
def test_stage_caps_apply_after_the_quota(monkeypatch, quota, expected):
    _machine(monkeypatch, cpus=32, quota=quota)
    assert _selectors() == expected


def test_destatis_never_exceeds_its_task_count(monkeypatch):
    _machine(monkeypatch, cpus=32, quota=None)
    assert destatis_csv._read_workers(3) == 3


def test_env_override_is_a_per_pool_limit(monkeypatch):
    _machine(monkeypatch, cpus=32, quota=2.0)
    monkeypatch.setenv(par.ENV_MAX_WORKERS, "5")
    assert _selectors() == {"shared": 5, "ages": 5, "destatis": 5, "z22": 5}
    monkeypatch.setenv(par.ENV_MAX_WORKERS, "0")
    for fn in (ages_stage._default_workers, lambda: destatis_csv._read_workers(22),
               z22._read_threads):
        with pytest.raises(ValueError):
            fn()


@pytest.mark.parametrize("platform,expected", [("win32", 61), ("linux", 126)])
@pytest.mark.parametrize("override", [False, True])
def test_windows_limit_of_a_process_pool_caps_the_default(monkeypatch, platform, expected, override):
    _machine(monkeypatch, cpus=128, quota=None)
    if override:
        monkeypatch.setenv(par.ENV_MAX_WORKERS, "126")
    monkeypatch.setattr(sys, "platform", platform)
    assert par.default_workers() == ages_stage._default_workers() == expected
    assert ("at most 61 on Windows" in par.describe_workers(expected)) == (platform == "win32")


def test_a_pool_accepts_the_most_workers_there_can_be(monkeypatch):
    _machine(monkeypatch, cpus=128, quota=None)
    ProcessPoolExecutor(max_workers=par.default_workers()).shutdown()   # starts no process
