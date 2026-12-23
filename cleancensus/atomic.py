"""Write an output file completely or not at all.

The completeness checks of the pipeline only see whether a file exists, so a file under
its final name must always be finished.
"""
from __future__ import annotations

import os
from contextlib import contextmanager, suppress
from pathlib import Path


@contextmanager
def replacing(path):
    """Yield a temporary path next to ``path`` that takes its place when the block succeeds.

    If the block fails, the temporary file is removed and ``path`` stays as it was. Close
    every writer inside the block: Windows can neither rename nor remove an open file.
    """
    path = Path(path)
    tmp = path.with_name(f"{path.stem}.tmp{path.suffix}")
    try:
        yield tmp
        os.replace(tmp, path)
    except BaseException:
        with suppress(OSError):   # the error of the block matters, not a leftover file
            tmp.unlink()
        raise
