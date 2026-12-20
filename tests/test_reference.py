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


def test_inverted_index_lists_every_document_once(document_inputs, tmp_path):
    job = jobs.inverted_index(document_inputs, tmp_path, reducers=2)
    documents = {}
    for path in document_inputs:
        for line in Path(path).read_text().splitlines():
            name, text = line.split("\t")
            documents[name] = collections.Counter(w.lower() for w in re.findall(r"[A-Za-z0-9]+", text))
    seen = 0
    for part in reference.run(job):
        for line in part.decode().splitlines():
            word, postings = line.split("\t")
            pairs = [p.split(":") for p in postings.split(",")]
            names = [name for name, _ in pairs]
            assert names == sorted(set(names))
            for name, count in pairs:
                assert documents[name][word] == int(count)
            assert len(names) == sum(1 for d in documents.values() if word in d)
            seen += 1
    assert seen == len(set().union(*documents.values()))


def test_grep_keeps_matching_lines_in_input_order(text_inputs, tmp_path):
    job = jobs.grep(text_inputs, tmp_path, pattern=r"\bkato\b|mira")
    expected = [line for path in text_inputs for line in Path(path).read_text().splitlines() if re.search(r"\bkato\b|mira", line)]
    got = [line.split("\t", 1)[1] for line in reference.run(job)[0].decode().splitlines()]
    assert expected and got == expected


def test_sort_concatenated_parts_are_the_sorted_input(sort_inputs, tmp_path):
    inputs, records = sort_inputs
    parts = reference.run(jobs.sort(inputs, tmp_path, reducers=4))
    assert b"".join(parts).decode().splitlines() == sorted(records)
    assert all(part for part in parts)


def test_sampled_split_points_balance_skewed_keys(sort_inputs):
    inputs, records = sort_inputs

    def largest_share(points):
        job = {"partitioner": "range", "split_points": points, "reducers": 4}
        counts = collections.Counter(reference.partition(job, r.split("\t")[0].encode()) for r in records)
        return max(counts.values()) / len(records)

    assert largest_share(jobs.sample_split_points(inputs, 4, sample=1000)) < 0.30
    assert largest_share(jobs.uniform_split_points(4)) > 0.60, "an even split of the alphabet is wrong for skewed keys"


def test_split_points_ascend_and_count():
    points = jobs.uniform_split_points(5)
    assert len(points) == 4 and points == sorted(points)


def test_text_is_reproducible_and_zipfian():
    a, b = data.text_lines(400, seed=5), data.text_lines(400, seed=5)
    assert a == b and a != data.text_lines(400, seed=6)
    counts = collections.Counter(w.lower() for line in a for w in re.findall(r"[a-z]+", line.lower()))
    top = [c for _, c in counts.most_common(10)]
    assert top[0] > 4 * top[-1], "the most common word should be several times more common than the tenth"


def test_web_graph_has_dangling_pages_and_no_self_links():
    graph = data.web_graph(500, seed=1)
    assert len(graph) == 500
    assert any(not targets for targets in graph.values())
    assert all(node not in targets and targets == sorted(set(targets)) for node, targets in graph.items())
    assert all(0 <= t < 500 for targets in graph.values() for t in targets)


def test_numpy_pagerank_sums_to_one_and_matches_a_dense_solve():
    graph = data.web_graph(120, seed=3)
    n, d = len(graph), 0.85
    rank = pagerank.numpy_pagerank(graph, 200, d)
    assert abs(rank.sum() - 1) < 1e-12
    matrix = np.zeros((n, n))
    for source, targets in graph.items():
        if targets:
            matrix[targets, source] = 1 / len(targets)
        else:
            matrix[:, source] = 1 / n
    exact = np.linalg.solve(np.eye(n) - d * matrix, np.full(n, (1 - d) / n))
    assert np.abs(rank - exact).max() < 1e-12


@pytest.mark.parametrize("iterations", [1, 4])
def test_pagerank_jobs_match_numpy(tmp_path, iterations):
    graph = data.web_graph(300, seed=4)
    inputs = pagerank.write_graph(tmp_path / "graph", graph, 3)
    ranks, history = pagerank.run(inputs, tmp_path / "pr", len(graph), iterations, reducers=3, on_cluster=False)
    expected = pagerank.numpy_pagerank(graph, iterations)
    mine = np.array([ranks[f"n{i:07d}"] for i in range(len(graph))])
    assert np.abs(mine - expected).max() < 1e-15
    assert len(history) == iterations + 1 and abs(mine.sum() - 1) < 1e-12


def test_pagerank_stops_at_the_tolerance(tmp_path):
    graph = data.web_graph(200, seed=5)
    inputs = pagerank.write_graph(tmp_path / "graph", graph, 2)
    _, history = pagerank.run(inputs, tmp_path / "pr", len(graph), 50, reducers=2, on_cluster=False, tolerance=1e-3)
    assert len(history) < 30 and history[-1]["l1_change"] < 1e-3 <= history[-2]["l1_change"]
