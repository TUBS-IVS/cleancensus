"""Every frozen reference copy must be an unedited copy of real repository code (see _reference_guard).

Each copy is also pinned to the exact commit it claims to be (review R1-09): the
``*_main.py`` copies are main at bab5899, the base of PR #5. Intermediate copies carry
the commit in their file name. A blob that only occurs later in the history would pass
the generic provenance check, but not the pin.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests._reference_guard import (
    REFERENCE_DIR,
    REPO_ROOT,
    ReferenceDrift,
    blob_id,
    blob_in_history,
    check_reference_file,
    check_reference_text,
    git_show,
    make_reference_text,
    parse_header,
    reference_text,
)

_REFS = sorted(p for p in REFERENCE_DIR.glob("*.py") if p.name != "__init__.py")
_GIT = git_show("HEAD", "pyproject.toml") is not None

BAB5899 = "bab5899f62a019c59f6695dcbbb625159cd8bfc6"   # main, the base of PR #5

# reference file -> (commit, source path, git blob id of the source at that commit)
PINNED = {
    "ages_stage_main.py": (BAB5899, "cleancensus/ages_stage.py",
                           "0c3981114a732520775c9b4274f33c690a568df8"),
    "destatis_csv_main.py": (BAB5899, "cleancensus/destatis_csv.py",
                             "7d9dd4ee306ada28adf877bda2553a735f341750"),
    "harmonization_main.py": (BAB5899, "cleancensus/harmonization.py",
                              "c9cc260124d3a2144cc0a5a0c2fe0c49cda95ae1"),
    "ingest_totals_main.py": (BAB5899, "cleancensus/ingest_totals.py",
                              "9c1b1ed089507d4b6c80efdfbd026a467bcee749"),
    "z22_main.py": (BAB5899, "cleancensus/z22.py",
                    "966fda9bedfeb061ce98bbf0c178c0ea8ee51b2d"),
    # intermediate references: PR #5 commits, used to isolate the later optimisations
    "harmonization_76789e8.py": ("76789e80c576e9f0ccc614a580790dbff3dfad3d",
                                 "cleancensus/harmonization.py",
                                 "d3978e30318de9b798710656e0aaab1539774681"),
    "z22_5615909.py": ("5615909680f219844f31616c51cdde4164d13a99", "cleancensus/z22.py",
                       "de50bced2181e375a83429598288229a750efdf4"),
    # the owners before [harmonize] expected_owners: what the switch gives when it is off
    "tenure_9292b18.py": ("9292b184dfdcbed20fff8b23ee1c0a7126af6267", "cleancensus/tenure.py",
                          "bfc7bbc2c7aa0b7fc957e33f194e2c3d466b0c94"),
    # main before the small-cell rules: their switches off must give the same files
    "stages_4c25742.py": ("4c257420ae65c8633fdb6e8e2e03ad846f2af022", "cleancensus/stages.py",
                          "be9e6d9463728a02fc3f3a94bbcef7c51278adfb"),
    "topics8_2116448.py": ("2116448d7c42b67f6590952e6b2983fb07b93e0b", "cleancensus/topics8.py",
                           "b699f9e3da6c3a7a80de29eeddb284c5a09cae84"),
}


def test_every_reference_copy_is_pinned():
    assert {p.name for p in _REFS} == set(PINNED)


@pytest.mark.parametrize("ref", _REFS, ids=[p.name for p in _REFS])
def test_reference_copy_matches_its_pin(ref):
    """Without git: the copy's header names the pinned source and blob."""
    _commit, source, blob = PINNED[ref.name]
    src, header_blob, _ = parse_header(ref.read_text(encoding="utf-8"))
    assert (src, header_blob) == (source, blob)
    if ref.name.endswith("_main.py"):
        assert _commit == BAB5899


@pytest.mark.skipif(not _GIT, reason="git not available")
@pytest.mark.parametrize("name", sorted(PINNED))
def test_pin_is_the_source_at_its_commit(name):
    """With git: the pinned blob is the source file at exactly the pinned commit."""
    commit, source, blob = PINNED[name]
    out = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", f"{commit}:{source}"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        pytest.skip(f"commit {commit[:12]} is not in this clone (shallow or squashed?)")
    assert out.stdout.strip() == blob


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


@pytest.mark.skipif(not _GIT, reason="git not available")
def test_provenance_finds_content_that_first_arose_in_a_merge(tmp_path, monkeypatch):
    """A version produced by an automatic merge of two sides exists only in the merge commit."""
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.com",
                        "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

    base = [f"line {i}\n" for i in range(10)]
    f = tmp_path / "f.txt"
    git("init", "-q")
    git("symbolic-ref", "HEAD", "refs/heads/main")  # "init -b" needs git 2.28
    f.write_text("".join(base), encoding="utf-8")
    git("add", "f.txt")
    git("commit", "-q", "-m", "base")
    git("checkout", "-q", "-b", "side")
    f.write_text("".join(["top\n"] + base[1:]), encoding="utf-8")
    git("commit", "-q", "-am", "side")
    git("checkout", "-q", "main")
    f.write_text("".join(base[:-1] + ["bottom\n"]), encoding="utf-8")
    git("commit", "-q", "-am", "main")
    git("merge", "-q", "--no-edit", "side")
    merged = f.read_text(encoding="utf-8")
    assert merged.startswith("top\n") and merged.endswith("bottom\n")

    monkeypatch.setattr("tests._reference_guard.REPO_ROOT", tmp_path)
    assert blob_in_history(blob_id(merged), "f.txt") is True
    assert blob_in_history(blob_id(merged + "never existed\n"), "f.txt") is False
    assert blob_in_history(blob_id(merged), "other.txt") is False
