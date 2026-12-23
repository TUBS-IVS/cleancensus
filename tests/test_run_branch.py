"""tools/run_branch.py must also run where Python has no ``resource`` module (Windows)."""
import importlib
import json
import sys
from types import SimpleNamespace

import pytest


@pytest.fixture
def summary(tmp_path, monkeypatch, capsys):
    """Run the tool with a stubbed child process and the given ``resource`` module."""
    def run(resource):
        monkeypatch.setitem(sys.modules, "resource", resource)
        monkeypatch.delitem(sys.modules, "tools.run_branch", raising=False)
        module = importlib.import_module("tools.run_branch")
        monkeypatch.setattr(module, "subprocess", SimpleNamespace(
            run=lambda *args, **kw: SimpleNamespace(returncode=0), STDOUT=None))
        assert module.main(["--worktree", str(tmp_path), "--config", "c.toml",
                            "--log", str(tmp_path / "run.log")]) == 0
        return json.loads(capsys.readouterr().out)
    yield run
    sys.modules.pop("tools.run_branch", None)


def test_summary_leaves_out_memory_without_the_resource_module(summary):
    result = summary(None)  # None in sys.modules makes the import fail
    assert result["returncode"] == 0 and "peak_rss_gb" not in result


def test_summary_reports_peak_memory_where_it_can_be_measured(summary):
    fake = SimpleNamespace(RUSAGE_CHILDREN=-1,
                           getrusage=lambda who: SimpleNamespace(ru_maxrss=3*1024*1024))
    assert summary(fake)["peak_rss_gb"] == 3
