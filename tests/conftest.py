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


@pytest.fixture(scope="session")
def text_inputs(tmp_path_factory):
    return data.write_splits(tmp_path_factory.mktemp("text"), data.text_lines(1500, seed=1, vocabulary_size=800), 6)


@pytest.fixture(scope="session")
def document_inputs(tmp_path_factory):
    return data.write_splits(tmp_path_factory.mktemp("docs"), data.documents(300, seed=2), 5)


@pytest.fixture(scope="session")
def sort_inputs(tmp_path_factory):
    records = data.sort_records(3000, seed=3, skew=0.25)
    return data.write_splits(tmp_path_factory.mktemp("sort"), records, 5), records
