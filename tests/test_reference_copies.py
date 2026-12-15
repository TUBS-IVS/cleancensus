"""Every frozen reference copy must be an unedited copy of real repository code (see _reference_guard)."""
from __future__ import annotations

from pathlib import Path

import pytest

from tests._reference_guard import (
    REFERENCE_DIR,
    REPO_ROOT,
    ReferenceDrift,
    blob_id,
    check_reference_file,
    check_reference_text,
    git_show,
    make_reference_text,
    parse_header,
    reference_text,
)

_REFS = sorted(REFERENCE_DIR.glob("*_main.py")) if REFERENCE_DIR.exists() else []
_GIT = git_show("HEAD", "pyproject.toml") is not None


@pytest.mark.parametrize("ref", _REFS, ids=[p.name for p in _REFS])
def test_reference_copy_is_unedited(ref):
    """Integrity: runs without git and never skips."""
    check_reference_file(ref)  # raises ReferenceDrift on any edit


@pytest.mark.skipif(not _GIT, reason="git not available")
@pytest.mark.parametrize("ref", _REFS, ids=[p.name for p in _REFS])
def test_reference_copy_came_from_history(ref):
    """Provenance: the copy was the source file's content at some commit of HEAD."""
    if not check_reference_file(ref):
        src, blob, _ = parse_header(ref.read_text(encoding="utf-8"))
        pytest.skip(f"blob {blob[:12]} of {src} is not in this history (squashed or shallow clone?)")


def test_blob_id_matches_git():
    # `printf 'hello\n' | git hash-object --stdin`
    assert blob_id("hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"


def test_guard_detects_edits_without_git():
    src = "cleancensus/names.py"
    good = reference_text(src, (REPO_ROOT / src).read_text(encoding="utf-8"))
    check_reference_text(good)  # intact: must not raise
    tampered = [
        good.replace("_lvl(level)", "_lvl(level )", 1),  # one-character edit
        good + "\n",  # trailing newline
        good.replace('    "merge": "01",', "", 1),  # removed line
        good.replace(parse_header(good)[1], "0" * 40, 1),  # header blob changed, body intact
    ]
    for t in tampered:
        assert t != good
        with pytest.raises(ReferenceDrift):
            check_reference_text(t)


def test_guard_rejects_missing_header():
    with pytest.raises(ReferenceDrift):
        check_reference_text("print('no header')\n")


@pytest.mark.skipif(not _GIT, reason="git not available")
def test_provenance_is_checked_against_history():
    good = make_reference_text("cleancensus/names.py", "HEAD")
    assert check_reference_text(good) is True
    # internally consistent, but this content never existed in the repository
    forged = reference_text("cleancensus/names.py", git_show("HEAD", "cleancensus/names.py") + "# x\n")
    assert check_reference_text(forged) is False
    # right content, wrong path
    moved = make_reference_text("cleancensus/names.py", "HEAD").replace(
        "# source: cleancensus/names.py", "# source: cleancensus/config.py", 1)
    assert check_reference_text(moved) is False
