"""tools/verify_root.py must never let a candidate run write into the reference data
(review R1-04).

A ``--link`` is a symlink into the reference root, so any stage that writes that path
writes through to the reference. The tool refuses links to paths that enabled stages
may write (use ``--copy`` for those), and it keeps ``raw/z22`` private to the candidate
so that missing z22 downloads land there. The end-to-end tests run the real merge stage
(only the network and the table builder are stubbed) and compare SHA-256 hashes of the
whole reference tree before and after.
"""
from __future__ import annotations

import hashlib
import sys
import tomllib
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import verify_root  # noqa: E402

import cleancensus.pipeline as pl  # noqa: E402
from cleancensus import destatis_csv, names, z22  # noqa: E402
from cleancensus.config import load_config  # noqa: E402


def _tree_hashes(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink():
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


@pytest.fixture()
def golden(tmp_path):
    """A small reference data root: a partial z22 cache, Destatis/GENESIS dirs, and a
    partial merge cache (only the 10 km file)."""
    gd = tmp_path / "golden" / "data"
    (gd / "raw" / "z22" / "10km").mkdir(parents=True)
    feat, cat = next(iter(z22.FEATURE_MAP))
    (gd / "raw" / "z22" / "10km" / f"{feat}_{cat}.parquet").write_bytes(b"reference z22 file")
    (gd / "raw" / "destatis").mkdir()
    (gd / "raw" / "genesis").mkdir()
    (gd / "raw" / "genesis" / "table.csv").write_text("reference genesis\n")
    (gd / "work").mkdir()
    (gd / "outputs").mkdir()
    for lvl in ("10km", "1km", "100m"):
        (gd / "work" / names.work("totals", lvl)).write_bytes(b"reference totals " + lvl.encode())
    (gd / "work" / names.work("merge", "10km")).write_bytes(b"reference merge 10km")
    (gd / "work" / "backfilled_rows_log.csv").write_text("reference log\n")
    (gd / "outputs" / "zensus2022_grid_1km_de_v3_full.parquet").write_bytes(b"reference out")
    return gd


@pytest.fixture()
def symlinks(tmp_path_factory):
    """Skip where the user may not create symlinks (Windows without developer mode)."""
    folder = tmp_path_factory.mktemp("symlink")
    try:
        (folder / "link").symlink_to(folder / "target")
    except OSError as error:
        if getattr(error, "winerror", None) != 1314:  # ERROR_PRIVILEGE_NOT_HELD
            raise
        pytest.skip("verify_root needs the right to create symlinks (Windows: developer mode)")


def _build(tmp_path, gd, *argv):
    return verify_root.main(["--root", str(tmp_path / "cand"), "--golden-data", str(gd), *argv])


REFUSED = [
    ("merge", "work/01_merge_10km.parquet"),            # the review's example
    ("totals", "work/02_totals_100m.parquet"),
    ("ages", "work/03_ages_1km.parquet"),
    ("gender", "work/backfilled_rows_log.csv"),
    ("topics8", "work/cells_1km_with_binneds.parquet"),  # legacy alias of a stage output
    ("extend", "outputs/zensus2022_grid_1km_de_v3_full.parquet"),
]


@pytest.mark.parametrize("stage,rel", REFUSED, ids=[r[1] for r in REFUSED])
def test_link_to_a_path_an_enabled_stage_writes_is_refused(tmp_path, golden, stage, rel):
    before = _tree_hashes(golden)
    with pytest.raises(SystemExit) as info:
        _build(tmp_path, golden, "--stages", stage, "--link", rel)
    msg = str(info.value)
    assert rel in msg and stage in msg and "--copy" in msg
    assert _tree_hashes(golden) == before


@pytest.mark.parametrize("rel", ["outputs/.stage_timings.json",
                                 "outputs/person_household_conflicts_v3_full.parquet", "work/unknown_file.parquet",
                                 "raw/genesis/table.csv"])
def test_links_the_tool_cannot_prove_safe_are_refused(tmp_path, golden, rel):
    with pytest.raises(SystemExit):
        _build(tmp_path, golden, "--stages", "totals", "--link", rel)


@pytest.mark.usefixtures("symlinks")
def test_docstring_example_is_accepted(tmp_path, golden):
    """Links to predecessor files that the enabled stages only read."""
    for lvl in ("1km", "100m"):
        (golden / "work" / names.work("merge", lvl)).write_bytes(b"x")
    links = [f"work/{names.work('merge', lvl)}" for lvl in ("10km", "1km", "100m")]
    assert _build(tmp_path, golden, "--stages", "totals,ages", "--link", *links) == 0
    cand = tmp_path / "cand" / "data"
    assert all((cand / rel).is_symlink() for rel in links)
    assert "--link" in verify_root.__doc__ and "--stages totals,ages" in verify_root.__doc__


@pytest.mark.usefixtures("symlinks")
def test_raw_is_a_private_directory(tmp_path, golden):
    assert _build(tmp_path, golden, "--stages", "merge") == 0
    raw = tmp_path / "cand" / "data" / "raw"
    assert raw.is_dir() and not raw.is_symlink()
    assert (raw / "z22").is_dir() and not (raw / "z22").is_symlink()   # private copy
    z = next((raw / "z22" / "10km").iterdir())
    assert not z.is_symlink() and z.read_bytes() == b"reference z22 file"
    assert (raw / "genesis").is_symlink()                              # read-only source


@pytest.mark.usefixtures("symlinks")
def test_old_layout_raw_symlink_is_replaced(tmp_path, golden):
    cand = tmp_path / "cand" / "data"
    cand.mkdir(parents=True)
    (cand / "raw").symlink_to(golden / "raw", target_is_directory=True)
    before = _tree_hashes(golden)
    assert _build(tmp_path, golden, "--stages", "merge") == 0
    assert not (cand / "raw").is_symlink()
    assert _tree_hashes(golden) == before


def _fake_network_and_builder(monkeypatch):
    """The real run_merge_z22 with downloads and table building stubbed."""
    def fake_download(url, dest, retries=3):
        dest.write_bytes(b"downloaded " + url.encode())

    def fake_build(level, src_dir):
        gid = f"GITTER_ID_{level}"
        return pd.DataFrame({gid: [f"{level}-a", f"{level}-b"], "v": [1.0, 2.0]})

    monkeypatch.setattr(z22, "_download_file", fake_download)
    monkeypatch.setattr(z22, "build_merged_table", fake_build)
    monkeypatch.setattr(destatis_csv, "merge_destatis_tables", lambda level, d, **k: None)
    monkeypatch.setattr(destatis_csv, "require_fine_ages", lambda raw_dir: None)
    monkeypatch.setattr(destatis_csv, "check_fine_ages_total", lambda *a, **k: None)


@pytest.mark.usefixtures("symlinks")
@pytest.mark.parametrize("force", [False, True], ids=["partial_cache", "force"])
def test_reference_unchanged_after_a_real_merge_run(tmp_path, golden, monkeypatch, force):
    """Partial merge cache (merge_complete() is False, so merge writes all three
    levels) and a forced rerun: the reference tree keeps every byte and gains no file;
    z22 downloads and merge outputs land in the candidate root."""
    before = _tree_hashes(golden)
    assert _build(tmp_path, golden, "--stages", "merge",
                  "--copy", "work/01_merge_10km.parquet") == 0
    cfg = load_config(tmp_path / "cand" / "config.toml")
    assert not z22.merge_complete(cfg)
    _fake_network_and_builder(monkeypatch)

    pl.run_pipeline(cfg)
    if force:
        pl.run_pipeline(cfg, force=True)

    assert _tree_hashes(golden) == before
    cand = tmp_path / "cand" / "data"
    for lvl in ("10km", "1km", "100m"):
        assert (cand / "work" / names.work("merge", lvl)).stat().st_size > 0
    assert len(list((cand / "raw" / "z22" / "100m").iterdir())) == len(z22.FEATURE_MAP)
    assert (golden / "work" / names.work("merge", "10km")).read_bytes() == b"reference merge 10km"


@pytest.mark.usefixtures("symlinks")
def test_reference_unchanged_after_a_forced_run_with_links(tmp_path, golden, monkeypatch):
    """--force with linked predecessor files: the enabled stage writes only its own
    outputs; the linked reference files keep their bytes."""
    before = _tree_hashes(golden)
    assert _build(tmp_path, golden, "--stages", "merge",
                  "--link", *[f"work/{names.work('totals', l)}" for l in ("10km", "1km", "100m")]) == 0
    cfg = load_config(tmp_path / "cand" / "config.toml")
    _fake_network_and_builder(monkeypatch)
    pl.run_pipeline(cfg, force=True)
    assert _tree_hashes(golden) == before


def test_config_holds_the_paths_of_the_reference_as_they_are(tmp_path, monkeypatch):
    """TOML reads a backslash as an escape and the file as UTF-8."""
    monkeypatch.setattr(verify_root, "_build_raw", lambda raw, golden_raw: None)
    gd = tmp_path / "Prüfdaten"
    gd.mkdir()
    assert _build(tmp_path, gd) == 0
    path = tmp_path / "cand" / "config.toml"
    data = tomllib.loads(path.read_text(encoding="utf-8"))["data"]
    raw = gd.resolve() / "raw"
    assert Path(data["vg250_gpkg_path"]) == raw / "vg250" / "DE_VG250.gpkg"
    assert Path(data["gemeinde_age_csv_path"]).parent == raw / "genesis"
    assert load_config(path).regiostar_ref == raw / "regiostar" / "bbsr-referenz-gebietsstand-2022.xlsx"


@pytest.mark.parametrize("text", [r"C:\Users\new\data", 'with "quotes"', "Prüfdaten \U0001f4be"])
def test_toml_string_escapes_what_toml_treats_specially(text):
    assert tomllib.loads(f"key = {verify_root._toml_string(text)}") == {"key": text}
