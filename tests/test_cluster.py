"""Jobs on a real coordinator and worker processes. The claim under test, again and again: whatever
fails, the output files are byte for byte those of the single-process reference."""
import json
import subprocess

import pytest

from pymr import analysis, cluster, jobs, pagerank, reference, data

pytestmark = pytest.mark.cluster


def check(job, **run_options):
    expected = reference.run(job)
    result = cluster.run(job, **run_options)
    assert reference.read_output(job["out_dir"], job["reducers"]) == expected
    return result


def test_word_count(text_inputs, tmp_path):
    result = check(jobs.word_count(text_inputs, tmp_path), workers=3)
    s = result.summary
    assert s["map_tasks"] == 6 and s["reduce_tasks"] == 4 and s["attempts"] == 10 and s["failed"] == 0
    assert s["shuffle_records"] < s["map_records_emitted"], "the combiner should have merged repeated words"


def test_combiner_changes_the_shuffle_but_not_the_answer(text_inputs, tmp_path):
    without = check(jobs.word_count(text_inputs, tmp_path / "a", combine=False), workers=2)
    with_ = check(jobs.word_count(text_inputs, tmp_path / "b", combine=True), workers=2)
    assert without.summary["shuffle_records"] == without.summary["map_records_emitted"]
    assert with_.summary["shuffle_records"] < 0.6 * without.summary["shuffle_records"]
    assert reference.read_output(tmp_path / "a/out", 4) == reference.read_output(tmp_path / "b/out", 4)


@pytest.mark.built
@pytest.mark.parametrize("language", ["cpp", "rust", "java", "typescript"])
def test_word_count_in_every_language_gives_the_same_bytes(text_inputs, tmp_path, language):
    expected = reference.run(jobs.word_count(text_inputs, tmp_path / "python"))
    job = jobs.word_count(text_inputs, tmp_path / language, language=language)
    cluster.run(job, workers=2)
    assert reference.read_output(job["out_dir"], 4) == expected


def test_inverted_index(document_inputs, tmp_path):
    check(jobs.inverted_index(document_inputs, tmp_path, reducers=3), workers=3)


def test_sort(sort_inputs, tmp_path):
    inputs, records = sort_inputs
    job = jobs.sort(inputs, tmp_path, reducers=4)
    check(job, workers=3)
    assert b"".join(reference.read_output(job["out_dir"], 4)).decode().splitlines() == sorted(records)


def test_grep(text_inputs, tmp_path):
    check(jobs.grep(text_inputs, tmp_path, pattern="kato"), workers=2)
