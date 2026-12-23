"""Shared helpers for process-parallel work in the harmonization stages.

* :func:`default_workers` - how many worker processes to use: the CPUs this process may
  run on (affinity, capped by a cgroup CPU quota if one is set) minus 2, at least 1.
  ``CLEANCENSUS_MAX_WORKERS`` overrides it (tests, or throttling next to another job).
  On Windows it is at most 61, the most a process pool can wait for there.
* :func:`mp_context` - ``forkserver`` where available (safe even when the calling process
  has threads), else ``spawn``.
* :func:`partition_contiguous` / :func:`group_starts` - split an ordered list of
  independent groups (e.g. parent cells) into contiguous, cost-balanced chunks without
  ever splitting a group.
"""
from __future__ import annotations

import logging
import math
import os
import sys
from pathlib import Path

import numpy as np

ENV_MAX_WORKERS = "CLEANCENSUS_MAX_WORKERS"
RESERVED_CORES = 2
WINDOWS_MAX_WORKERS = 61   # ProcessPoolExecutor refuses more there


def _cgroup_cpu_limit() -> float | None:
    """CPU limit from a cgroup quota (v2 ``cpu.max`` or v1 cfs files), or None."""
    try:
        v2 = Path("/sys/fs/cgroup/cpu.max")
        if v2.exists():
            quota, period = v2.read_text().split()[:2]
            if quota != "max" and float(period) > 0:
                return float(quota) / float(period)
            return None
        q = Path("/sys/fs/cgroup/cpu/cpu.cfs_quota_us")
        p = Path("/sys/fs/cgroup/cpu/cpu.cfs_period_us")
        if q.exists() and p.exists():
            quota, period = float(q.read_text()), float(p.read_text())
            if quota > 0 and period > 0:
                return quota / period
    except (OSError, ValueError):
        pass
    return None


def usable_cpus() -> int:
    """CPUs this process may use: affinity-aware count, capped by a cgroup quota."""
    count = os.process_cpu_count() if hasattr(os, "process_cpu_count") else os.cpu_count()
    count = count or 1
    limit = _cgroup_cpu_limit()
    if limit is not None:
        count = min(count, max(1, math.ceil(limit)))
    return count


def default_workers() -> int:
    """Worker processes to use: usable CPUs minus 2 (min 1), or the env override; at most
    WINDOWS_MAX_WORKERS on Windows."""
    env = os.environ.get(ENV_MAX_WORKERS, "").strip()
    if env:
        n = int(env)
        if n < 1:
            raise ValueError(f"{ENV_MAX_WORKERS} must be >= 1, got {env!r}")
    else:
        n = max(1, usable_cpus() - RESERVED_CORES)
    return min(n, WINDOWS_MAX_WORKERS) if sys.platform == "win32" else n


def describe_workers(workers: int) -> str:
    env = os.environ.get(ENV_MAX_WORKERS, "").strip()
    source = f"{ENV_MAX_WORKERS}={env}" if env else f"{usable_cpus()} usable CPUs - {RESERVED_CORES}"
    if sys.platform == "win32" and workers == WINDOWS_MAX_WORKERS:
        source += f", at most {WINDOWS_MAX_WORKERS} on Windows"
    return f"{workers} worker(s) ({source})"


def mp_context():
    import multiprocessing as mp

    return mp.get_context("forkserver" if "forkserver" in mp.get_all_start_methods() else "spawn")


def worker_logging_initargs() -> tuple:
    """Arguments for :func:`init_worker_logging`, mirroring the parent's configuration.

    forkserver/spawn workers start with a fresh logging setup; without this, DEBUG
    diagnostics emitted inside workers (``-v``) would be lost.
    """
    root = logging.getLogger("cleancensus")
    if not root.handlers:
        return (None,)
    return (logging.getLevelName(root.getEffectiveLevel()),)


def init_worker_logging(level: str | None) -> None:
    if level is None:
        return
    from cleancensus.logsetup import setup_logging

    setup_logging(level)


def partition_contiguous(weights, n_chunks: int) -> list[tuple[int, int]]:
    """Split ``range(len(weights))`` into <= n_chunks contiguous, non-empty ranges of
    roughly equal total weight. Items (groups) are never split."""
    n = len(weights)
    if n == 0:
        return []
    n_chunks = max(1, min(int(n_chunks), n))
    cum = np.cumsum(np.asarray(weights, dtype=np.float64))
    targets = cum[-1] * np.arange(1, n_chunks) / n_chunks
    cuts = np.searchsorted(cum, targets, side="left") + 1
    cuts = np.unique(np.clip(cuts, 1, n - 1)) if n > 1 else np.empty(0, dtype=np.int64)
    bounds = [0, *cuts.tolist(), n]
    return list(zip(bounds[:-1], bounds[1:]))


def group_starts(sizes) -> np.ndarray:
    """Row offsets of consecutive groups: [0, s0, s0+s1, ...]."""
    return np.concatenate(([0], np.cumsum(np.asarray(sizes, dtype=np.int64)))).astype(np.int64)
