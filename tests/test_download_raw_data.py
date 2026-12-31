"""tools/download_raw_data.sh: integrity failures fail the run (review R1-10).

The script runs against a temporary raw directory (CLEANCENSUS_RAW_DIR) with a stub
``curl`` on PATH that serves local fixture files by URL basename. No network access.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from cleancensus.destatis_csv import DESTATIS_FINE_AGES, DESTATIS_TABLES, DESTATIS_TOTALS_ONLY
from tests.test_national_age_vector import _verify_raw_data

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "download_raw_data.sh"
VG250_ZIP = "vg250_01-01.utm32s.gpkg.ebenen.zip"
VG250_MEMBER = "vg250_01-01.utm32s.gpkg.ebenen/vg250_ebenen_0101/DE_VG250.gpkg"
BBSR = "raumgliederungen-referenzen-2022.xlsx"
GPKG = b"SQLite format 3\x00" + b"\x00" * 64

FAKE_CURL = r'''#!/usr/bin/env bash
out=""; url=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -A|-w|--retry|--retry-delay) shift 2 ;;
    -*) shift ;;
    *) url="$1"; shift ;;
  esac
done
name="${url##*/}"; name="${name%%\?*}"
[[ -f "$FAKE_CURL_DIR/$name" ]] || exit 22
cp "$FAKE_CURL_DIR/$name" "$out"
'''


def _destatis_names() -> list[str]:
    text = SCRIPT.read_text(encoding="utf-8")
    block = text.split("DESTATIS_ZIPS=(", 1)[1].split(")", 1)[0]
    return re.findall(r"^\s+(\S+\.zip)\s*$", block, re.MULTILINE)


def _zip(path: Path, members: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)


@pytest.fixture()
def env(tmp_path):
    """Fixture server with valid files for every source, an empty raw dir, stub curl."""
    # This fixture is also imported by the restart advice tests.
    if shutil.which("bash") is None or shutil.which("unzip") is None:
        pytest.skip("needs bash and unzip")
    # Never let a test write into the repository's data/raw.
    assert 'CLEANCENSUS_RAW_DIR' in SCRIPT.read_text(encoding="utf-8"), \
        "download_raw_data.sh must honour CLEANCENSUS_RAW_DIR"
    served = tmp_path / "served"
    served.mkdir()
    for z in _destatis_names():
        _zip(served / z, {"data.csv": b"a;b\n1;2\n"})
    _zip(served / BBSR, {"xl/workbook.xml": b"<workbook/>"})
    _zip(served / VG250_ZIP, {VG250_MEMBER: GPKG})
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "curl").write_text(FAKE_CURL, encoding="utf-8", newline="\n")
    (bin_dir / "curl").chmod(0o755)
    raw = tmp_path / "raw"
    environ = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
               "CLEANCENSUS_RAW_DIR": raw.as_posix(), "FAKE_CURL_DIR": served.as_posix()}
    return served, raw, environ


def _run(environ, *args):
    p = subprocess.run([shutil.which("bash"), SCRIPT.as_posix(), *args], env=environ, capture_output=True,
                       text=True, timeout=120)
    return p.returncode, p.stdout + p.stderr


def test_the_script_fetches_every_archive_of_the_registries():
    assert sorted(_destatis_names()) == sorted([*DESTATIS_TABLES, *DESTATIS_TOTALS_ONLY, *DESTATIS_FINE_AGES])


FINE_AGES_ZIP, = DESTATIS_FINE_AGES
_10KM, _1KM = DESTATIS_FINE_AGES[FINE_AGES_ZIP]["csv_names"].values()
_100M = DESTATIS_FINE_AGES[FINE_AGES_ZIP]["cell_csv"]


@pytest.mark.parametrize("members, message", [
    ([_10KM, _1KM, _100M], None),
    ([f"some folder/{_10KM}", f"other/{_1KM}", _100M], None),
    ([_10KM, _100M], f"{FINE_AGES_ZIP} [1km]"),
    ([_10KM, _1KM, _100M, f"copy/{_1KM}"], f"{FINE_AGES_ZIP} [1km]"),
    ([_10KM, f"old_{_1KM}", _100M], f"{FINE_AGES_ZIP} [1km]"),
    ([_10KM, _1KM], f"{FINE_AGES_ZIP} [100m]"),
    (None, f"missing: {FINE_AGES_ZIP}"),
])
def test_verify_raw_data_checks_every_archive(tmp_path, monkeypatch, capsys, members, message):
    """The fine age groups by file name, all others by full path."""
    for name, spec in (DESTATIS_TABLES | DESTATIS_TOTALS_ONLY).items():
        (tmp_path / "destatis").mkdir(exist_ok=True)
        _zip(tmp_path / "destatis" / name, dict.fromkeys(spec["csv_names"].values(), b"x"))
    if members:
        _zip(tmp_path / "destatis" / FINE_AGES_ZIP, dict.fromkeys(members, b"x"))
    tool = _verify_raw_data()
    monkeypatch.setattr(tool, "RAW", tmp_path)
    assert tool.check_destatis() is (message is None)
    out = capsys.readouterr().out
    assert ("23 ZIPs, 69 member paths verified" if message is None else message) in out


def test_verify_raw_data_wants_the_full_member_path_of_the_other_archives(tmp_path, monkeypatch, capsys):
    (tmp_path / "destatis").mkdir()
    name, spec = next((n, s) for n, s in DESTATIS_TABLES.items() if "/" in s["csv_names"]["1km"])
    _zip(tmp_path / "destatis" / name, {m.rsplit("/", 1)[-1]: b"x" for m in spec["csv_names"].values()})
    tool = _verify_raw_data()
    monkeypatch.setattr(tool, "RAW", tmp_path)
    assert not tool.check_destatis()
    assert f"{name} [1km] missing member: {spec['csv_names']['1km']}" in capsys.readouterr().out


def test_all_sources_valid(env):
    _, raw, environ = env
    code, out = _run(environ)
    assert code == 0, out
    assert (raw / "vg250" / "DE_VG250.gpkg").read_bytes() == GPKG
    assert len(list((raw / "destatis").glob("*.zip"))) == len(_destatis_names()) == 23
    assert "23/23 ZIPs present, 0 corrupt" in out


def test_missing_vg250_member_fails(env):
    served, raw, environ = env
    _zip(served / VG250_ZIP, {"other/path/DE_VG250.gpkg": GPKG})   # wrong member path
    code, out = _run(environ)
    assert code == 1, out
    assert "FAIL  VG250" in out
    assert "extracted DE_VG250.gpkg" not in out
    assert not (raw / "vg250" / "DE_VG250.gpkg").exists()


def test_empty_vg250_member_fails(env):
    served, raw, environ = env
    _zip(served / VG250_ZIP, {VG250_MEMBER: b""})
    code, out = _run(environ)
    assert code == 1 and "FAIL  VG250" in out
    assert not (raw / "vg250" / "DE_VG250.gpkg").exists()


def test_corrupt_cached_destatis_zip_without_replacement_fails(env):
    served, raw, environ = env
    name = _destatis_names()[0]
    (raw / "destatis").mkdir(parents=True)
    (raw / "destatis" / name).write_bytes(b"<html>truncated</html>")
    (served / name).unlink()                                     # no replacement online
    code, out = _run(environ)
    assert code == 1, out
    assert f"CORRUPT: {name}" in out and "1 corrupt" in out
    assert (raw / "destatis" / name).read_bytes() == b"<html>truncated</html>"


def test_corrupt_cached_destatis_zip_is_replaced(env):
    served, raw, environ = env
    name = _destatis_names()[0]
    (raw / "destatis").mkdir(parents=True)
    (raw / "destatis" / name).write_bytes(b"<html>truncated</html>")
    code, out = _run(environ)
    assert code == 0, out
    assert zipfile.is_zipfile(raw / "destatis" / name)
    assert "0 corrupt" in out


@pytest.mark.parametrize("replacement", ["missing", "corrupt"])
def test_force_keeps_a_good_cached_file_when_the_replacement_fails(env, replacement):
    served, raw, environ = env
    assert _run(environ)[0] == 0
    name = _destatis_names()[3]
    good = (raw / "destatis" / name).read_bytes()
    if replacement == "missing":
        (served / name).unlink()
    else:
        (served / name).write_bytes(b"not a zip")
    code, out = _run(environ, "--force")
    assert code == 1, out
    assert f"FAIL  {name}" in out
    assert (raw / "destatis" / name).read_bytes() == good
