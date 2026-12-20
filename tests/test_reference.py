"""The single-process reference and the pieces around it; no cluster needed."""
import collections
import re
from pathlib import Path

import numpy as np
import pytest

from pymr import data, jobs, pagerank, reference


def test_fnv1a_known_values():
    assert reference.fnv1a(b"") == 0x811C9DC5
    assert reference.fnv1a(b"a") == 0xE40C292C
    assert reference.fnv1a(b"foobar") == 0xBF9CF968


def test_range_partition_boundaries():
    job = {"partitioner": "range", "split_points": ["g", "p"], "reducers": 3}
    assert [reference.partition(job, k) for k in (b"", b"fzz", b"g", b"ozz", b"p", b"zebra")] == [0, 0, 1, 1, 2, 2]
