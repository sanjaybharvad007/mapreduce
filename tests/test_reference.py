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


def test_word_count_matches_a_counter(text_inputs, tmp_path):
    job = jobs.word_count(text_inputs, tmp_path, reducers=3)
    counted = collections.Counter()
    for path in text_inputs:
        counted.update(w.lower() for w in re.findall(r"[A-Za-z0-9]+", Path(path).read_text()))
    got = {}
    for r, part in enumerate(reference.run(job)):
        for line in part.decode().splitlines():
            word, count = line.split("\t")
            assert reference.fnv1a(word.encode()) % 3 == r, "every word is in the partition its hash names"
            got[word] = int(count)
    assert got == dict(counted)


def test_each_part_is_sorted_by_key(text_inputs, tmp_path):
    for part in reference.run(jobs.word_count(text_inputs, tmp_path)):
        keys = [line.split(b"\t")[0] for line in part.splitlines()]
        assert keys == sorted(keys) and len(keys) == len(set(keys))
