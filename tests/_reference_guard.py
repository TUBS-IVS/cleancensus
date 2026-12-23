"""Frozen reference copies of the code being optimised, and the guard that keeps them honest.

Equivalence tests compare a new implementation against a *frozen verbatim copy* of the
implementation it replaces (``tests/reference/*_main.py``). A reference that drifted (an
accidental edit, a "fix") would make those tests meaningless, so every reference file
carries a header naming its source file and the git blob id of that file's content.

Header format (first lines of the reference file)::

    # FROZEN REFERENCE - DO NOT EDIT.
    # source: cleancensus/ages_stage.py
    # blob: 3f1c...  (git blob id of the verbatim copy below)
    # ---- verbatim copy below this line ----

Two checks, by :func:`check_reference_text`:

1. **Integrity** (always, git not needed): the git blob id of everything below the marker
   line must equal the header's blob id. Any edit of the copy changes its id.
2. **Provenance** (needs git): the blob must occur in the history of ``HEAD`` at the
   ``source`` path, i.e. the copy really was that file's content at some commit. Blob ids
   identify content, not commits, so this survives rebases and cherry-picks. It cannot be
   verified when git is missing or the history no longer contains the blob (for example
   after a squash merge); then the check returns False instead of True.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

MARKER = "# ---- verbatim copy below this line ----\n"
REFERENCE_DIR = Path(__file__).resolve().parent / "reference"
REPO_ROOT = Path(__file__).resolve().parent.parent


class ReferenceDrift(AssertionError):
    pass


def blob_id(text: str) -> str:
    """Git blob id (sha1 of ``blob <len>\\0<bytes>``) of ``text`` encoded as UTF-8."""
    data = text.encode("utf-8")
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def parse_header(text: str) -> tuple[str, str, str]:
    """Return (source_path, blob_id, verbatim_body) of a reference file's text."""
    if MARKER not in text:
        raise ReferenceDrift("reference file has no verbatim marker line")
    head, body = text.split(MARKER, 1)
    src = re.search(r"^# source: (\S+)$", head, re.MULTILINE)
    blob = re.search(r"^# blob: ([0-9a-f]{40})$", head, re.MULTILINE)
    if not src or not blob:
        raise ReferenceDrift("reference header must name '# source:' and '# blob:'")
    return src.group(1), blob.group(1), body


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.decode("utf-8")


def git_show(rev: str, path: str) -> str | None:
    """Content of ``path`` at ``rev``, or None if git or the revision is unavailable."""
    return _git("show", f"{rev}:{path}")


def blob_in_history(blob: str, path: str) -> bool:
    """True if ``path`` had content ``blob`` at some commit in the history of HEAD
    (``-m``: a version that first arose in an automatic merge shows no diff otherwise)."""
    out = _git("log", "-1", "-m", "--format=%H", f"--find-object={blob}", "HEAD", "--", path)
    return bool(out and out.strip())


def check_reference_text(text: str) -> bool:
    """Raise ReferenceDrift if the copy was edited; True if its provenance is verified in
    git, False if it is intact but git cannot confirm where it came from."""
    src, blob, body = parse_header(text)
    actual = blob_id(body)
    if actual != blob:
        detail = ""
        original = _git("cat-file", "-p", blob)
        if original is not None:
            a, b = body.splitlines(), original.splitlines()
            first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            detail = (
                f" first difference at line {first + 1} "
                f"(reference: {a[first] if first < len(a) else '<EOF>'!r} | "
                f"original: {b[first] if first < len(b) else '<EOF>'!r})"
            )
        raise ReferenceDrift(
            f"reference copy of {src} was edited: body blob {actual[:12]} != header blob "
            f"{blob[:12]}.{detail}"
        )
    return blob_in_history(blob, src)


def check_reference_file(path: Path) -> bool:
    return check_reference_text(Path(path).read_text(encoding="utf-8"))


def reference_text(source: str, content: str) -> str:
    """Build the text of a reference file for ``source`` with the given verbatim content."""
    return (
        "# FROZEN REFERENCE - DO NOT EDIT.\n"
        f"# source: {source}\n"
        f"# blob: {blob_id(content)}\n"
        "# Verbatim copy of the implementation before the optimisation, used as the ground\n"
        "# truth by the equivalence tests. Guarded by tests/test_reference_copies.py.\n"
        + MARKER
        + content
    )


def make_reference_text(source: str, rev: str) -> str:
    """Build the text of a reference file from ``source`` at git revision ``rev``."""
    original = git_show(rev, source)
    if original is None:
        raise RuntimeError(f"cannot read {source}@{rev} from git")
    return reference_text(source, original)
