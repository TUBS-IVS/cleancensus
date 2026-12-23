import logging

import pytest


@pytest.fixture(autouse=True)
def _logs_reach_caplog(monkeypatch):
    """setup_logging stops the "cleancensus" logger from propagating, and caplog listens at the root.

    Without this, a test that reads the log fails once any test before it has called setup_logging.
    """
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
