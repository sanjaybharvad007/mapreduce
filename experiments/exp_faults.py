"""Experiment 1: does anything that fails change the output?  (README, finding 1)

Four applications, each run many times with workers that die at random points and with workers killed
from outside; every run's output files are compared, byte for byte, with the single-process reference.
Then word count at increasing crash rates, to see what the failures cost.
"""
from common import median, save, scratch

from pymr import analysis, cluster, data, jobs, pagerank, reference

SEEDS = 12


def applications(root):
    text = data.write_splits(root / "text", data.text_lines(6000, seed=1), 8)
    docs = data.write_splits(root / "docs", data.documents(1200, seed=2), 8)
    records = data.sort_records(12000, seed=3, skew=0.2)
    sort_in = data.write_splits(root / "sort", records, 8)
    return {
        "word count (combiner)": lambda s: jobs.word_count(text, s, reducers=4),
        "inverted index": lambda s: jobs.inverted_index(docs, s, reducers=4),
        "sort (range partitioner)": lambda s: jobs.sort(sort_in, s, reducers=4),
        "grep": lambda s: jobs.grep(text, s, pattern="kato|mira"),
    }


def main():
    root = scratch("faults")
    rows = []
    for name, make in applications(root).items():
        expected = reference.run(make(root / "ref"))
        for mode in ("no faults", "random crashes", "kill -9"):
            identical = runs = lost = attempts = redone = 0
            for seed in range(SEEDS if mode != "no faults" else 3):
                job = make(root / "run")
                if mode == "random crashes":
                    faults = cluster.Faults(crash=0.04, seed=seed)
                elif mode == "kill -9":
                    # Kill two different workers at times that depend on the seed; each is replaced.
                    # Tasks are padded to 60 ms so that even the fastest job is still running when the kills land.
                    faults = cluster.Faults(kill_at=[(0.10 + 0.05 * (seed % 5), seed % 3), (0.30 + 0.04 * (seed % 4), (seed + 1) % 3)],
                                            slow_ms={0: 60, 1: 60, 2: 60}, seed=seed)
                else:
                    faults = cluster.Faults()
                result = cluster.run(job, workers=3, faults=faults)
                runs += 1
                identical += reference.read_output(job["out_dir"], job["reducers"]) == expected
                lost += result.workers_started - 3
                attempts += result.summary["attempts"]
                redone += result.summary["map_outputs_lost"]
            tasks = len(make(root / "x")["inputs"]) + make(root / "x")["reducers"]
            rows.append({"application": name, "mode": mode, "runs": runs, "identical": identical, "workers_died": lost,
                         "attempts_per_run": attempts / runs, "tasks": tasks, "map_outputs_redone": redone})
            print(rows[-1], flush=True)

    # The same failures with PageRank: ranks must be equal as floating-point numbers, not merely close.
    graph = data.web_graph(600, seed=4)
    inputs = pagerank.write_graph(root / "graph", graph, 4)
    expected, _ = pagerank.run(inputs, root / "pr-ref", len(graph), 3, on_cluster=False)
    equal = died = 0
    for seed in range(6):
        ranks, history = pagerank.run(inputs, root / "pr-run", len(graph), 3, workers=3, faults=cluster.Faults(crash=0.04, seed=seed))
        equal += ranks == expected
        died += sum(h["summary"]["workers_seen"] - 3 for h in history)
    rows.append({"application": "PageRank (4 chained jobs)", "mode": "random crashes", "runs": 6, "identical": equal, "workers_died": died,
                 "attempts_per_run": None, "tasks": None, "map_outputs_redone": None})
    print(rows[-1], flush=True)

    # What failures cost: word count at increasing crash rates.
    text = data.write_splits(root / "cost", data.text_lines(12000, seed=5), 12)
    cost = []
    for crash in (0.0, 0.01, 0.02, 0.05, 0.10):
        times, attempts, wasted, died, same = [], [], [], [], 0
        expected = reference.run(jobs.word_count(text, root / "ref2"))
        for seed in range(5):
            job = jobs.word_count(text, root / "cost-run")
            result = cluster.run(job, workers=3, faults=cluster.Faults(crash=crash, seed=100 + seed))
            same += reference.read_output(job["out_dir"], 4) == expected
            times.append(result.summary["millis"])
            attempts.append(result.summary["attempts"])
            wasted.append(analysis.wasted_fraction(result.events))
            died.append(result.workers_started - 3)
        cost.append({"crash_probability": crash, "median_ms": median(times), "min_ms": min(times), "max_ms": max(times),
                     "median_attempts": median(attempts), "tasks": 16, "median_wasted_fraction": median(wasted),
                     "median_workers_died": median(died), "identical": same, "runs": 5})
        print(cost[-1], flush=True)
    save("faults", {"correctness": rows, "cost": cost})


if __name__ == "__main__":
    main()
