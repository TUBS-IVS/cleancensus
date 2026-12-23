"""tools/download_zensus_grid.py: the exit code tells whether every download worked."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import download_zensus_grid as tool  # noqa: E402


@pytest.mark.parametrize("failing,code", [((), 0), (("a",), 1), (("a", "b"), 1)])
def test_exit_code_reports_failed_downloads(tmp_path, monkeypatch, capsys, failing, code):
    manifest = tmp_path / "m.toml"
    manifest.write_text(
        'base = "https://example.invalid"\nblob = "x"\n'
        '[[topic]]\nname = "a"\nzip = "a.zip"\n[[topic]]\nname = "b"\nzip = "b.zip"\n'
        '[[topic]]\nname = "no address yet"\nzip = ""\n', encoding="utf-8")
    monkeypatch.setattr(tool, "download_topic", lambda url, zip_path, csv_dir:
                        "failed:HTTP 404" if zip_path.stem in failing else "downloaded")
    monkeypatch.setattr(sys, "argv", ["tool", "--manifest", str(manifest), "--out", str(tmp_path)])
    assert tool.main() == code
    assert f"{len(failing)} failed" in capsys.readouterr().out
