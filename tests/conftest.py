import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pymr import cluster, data  # noqa: E402


def pytest_collection_modifyitems(config, items):
    if not (cluster.COORDINATOR.exists() and cluster.WORKER.exists()):
        skip = pytest.mark.skip(reason="run `make build` first")
        for item in items:
            if "cluster" in item.keywords or "built" in item.keywords:
                item.add_marker(skip)
