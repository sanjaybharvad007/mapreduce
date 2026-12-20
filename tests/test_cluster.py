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


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_crashing_workers_do_not_change_the_output(text_inputs, tmp_path, seed):
    result = check(jobs.word_count(text_inputs, tmp_path), workers=3, faults=cluster.Faults(crash=0.04, seed=seed))
    assert result.summary["done"]


def test_crashes_actually_happen_at_this_rate(text_inputs, tmp_path):
    lost = 0
    for seed in range(4):
        lost += check(jobs.inverted_index(text_inputs, tmp_path / str(seed)), workers=3, faults=cluster.Faults(crash=0.08, seed=seed)).workers_started - 3
    assert lost > 0, "the test above would prove nothing if no worker ever crashed"


def test_killed_worker_with_local_disk_reruns_its_map_tasks(text_inputs, tmp_path):
    # The worker is killed as soon as one of its map tasks has been accepted. Every task is padded to
    # 150 ms, so the rest of the job outlasts the 600 ms it takes to notice the loss.
    faults = cluster.Faults(slow_ms={0: 150, 1: 150, 2: 150}, kill_after_maps=[(0, 1)], respawn=False)
    result = check(jobs.word_count(text_inputs, tmp_path, local_disk=True), workers=3, faults=faults)
    s = result.summary
    assert s["workers_lost"] == 1
    assert s["map_outputs_lost"] >= 1 and s["attempts"] > 10
    assert len(analysis.run(result.events, "reexecuted")) == s["map_outputs_lost"]


def test_killed_worker_with_shared_storage_keeps_finished_map_output(text_inputs, tmp_path):
    faults = cluster.Faults(slow_ms={0: 150, 1: 150, 2: 150}, kill_after_maps=[(0, 1)], respawn=False)
    result = check(jobs.word_count(text_inputs, tmp_path, local_disk=False), workers=3, faults=faults)
    assert result.summary["workers_lost"] == 1 and result.summary["map_outputs_lost"] == 0


def test_backup_tasks_route_around_a_slow_worker(text_inputs, tmp_path):
    slow = cluster.Faults(slow_ms={0: 2500})
    with_backup = check(jobs.word_count(text_inputs, tmp_path / "a", backup=True), workers=3, faults=slow)
    without = check(jobs.word_count(text_inputs, tmp_path / "b", backup=False), workers=3, faults=slow)
    assert with_backup.summary["backups_won"] >= 1
    assert with_backup.summary["millis"] < 0.7 * without.summary["millis"]


def test_a_failing_command_fails_the_job_instead_of_retrying_forever(text_inputs, tmp_path):
    job = jobs.base("broken", text_inputs, tmp_path, 2, map=["false"], reduce=["cat"])
    with pytest.raises(cluster.JobFailed, match="failed 4 times"):
        cluster.run(job, workers=2, limit=20)


def test_pagerank_on_the_cluster_with_crashes_equals_the_reference(tmp_path):
    graph = data.web_graph(250, seed=6)
    inputs = pagerank.write_graph(tmp_path / "graph", graph, 3)
    expected, _ = pagerank.run(inputs, tmp_path / "ref", len(graph), 2, reducers=3, on_cluster=False)
    ranks, history = pagerank.run(inputs, tmp_path / "run", len(graph), 2, reducers=3, workers=3, faults=cluster.Faults(crash=0.03, seed=2))
    assert ranks == expected, "not close: equal, because the order of every floating-point sum is fixed"
    assert all(h["summary"]["done"] for h in history)


def test_event_log_queries(text_inputs, tmp_path):
    job = jobs.word_count(text_inputs, tmp_path)
    result = cluster.run(job, workers=3)
    attempts = analysis.run(result.events, "attempts")
    assert len(attempts) == result.summary["attempts"] and set(attempts["outcome"]) == {"done"}
    from_file = analysis.run(tmp_path / "work" / "events.jsonl", "attempts")
    assert from_file.equals(attempts) or len(from_file) == len(attempts)
    workers = analysis.run(result.events, "workers")
    assert workers["accepted"].sum() == 10 and not workers["lost"].any()
    phases = analysis.run(result.events, "phases").set_index("kind")
    assert phases.loc["map", "last_done"] <= phases.loc["reduce", "first_assigned"]
    assert analysis.wasted_fraction(result.events) == 0.0


def test_bad_job_file_is_rejected(tmp_path):
    bad = tmp_path / "job.json"
    bad.write_text(json.dumps({"inputs": [], "map": ["cat"], "reduce": ["cat"], "reducers": 1, "work_dir": "w", "out_dir": "o"}))
    process = subprocess.run([str(cluster.COORDINATOR), "-job", str(bad)], capture_output=True, text=True)
    assert process.returncode == 2 and "at least one input" in process.stderr
