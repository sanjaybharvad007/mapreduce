"""Experiments 6, 7 and 8: the applications.  (README, findings 6, 7 and 8)

6. Word count written in five languages: same bytes out, different speed, and how much of the time is
   the language starting up.
7. PageRank as chained jobs against NumPy, and what the framework costs per iteration.
8. More workers than cores.
"""
import subprocess
import time
from pathlib import Path

import numpy as np
from common import median, save, scratch

from pymr import cluster, data, jobs, pagerank, reference


def languages(root):
    lines = data.text_lines(160000, seed=1, vocabulary_size=20000)
    megabytes = sum(len(line) + 1 for line in lines) / 1e6
    rows = []
    for splits in (4, 32):
        text = data.write_splits(root / f"text-{splits}", lines, splits)
        expected = None
        for language in jobs.WORD_COUNT:
            times, app = [], []
            for _ in range(3):
                job = jobs.word_count(text, root / "run", language=language)
                result = cluster.run(job, workers=2)
                times.append(result.summary["millis"])
                app.append(sum(e["stats"]["app_millis"] for e in result.events if e["event"] == "done"))
            parts = reference.read_output(job["out_dir"], 4)
            expected = expected or parts
            rows.append({"language": language, "splits": splits, "megabytes": megabytes, "median_ms": median(times),
                         "megabytes_per_second": megabytes / (median(times) / 1000), "median_app_ms": median(app),
                         "same_bytes_as_python": parts == expected})
            print(rows[-1], flush=True)
    # Start-up: the map command on an empty input.
    startup = {}
    for language, (map_command, _) in jobs.WORD_COUNT.items():
        samples = []
        for _ in range(7):
            begin = time.perf_counter()
            subprocess.run(map_command, input=b"", capture_output=True, check=True)
            samples.append((time.perf_counter() - begin) * 1000)
        startup[language] = median(samples)
    print(startup, flush=True)
    return {"rows": rows, "startup_ms": startup}


def pagerank_experiment(root):
    nodes, iterations = 20000, 20
    graph = data.web_graph(nodes, seed=1)
    edges = sum(len(t) for t in graph.values())
    inputs = pagerank.write_graph(root / "graph", graph, 4)
    out = {"nodes": nodes, "edges": edges, "dangling_pages": sum(1 for t in graph.values() if not t), "iterations": iterations, "runs": []}
    for language in ("python", "rust"):
        begin = time.time()
        ranks, history = pagerank.run(inputs, root / f"pr-{language}", nodes, iterations, workers=2, language=language)
        seconds = time.time() - begin
        mine = np.array([ranks[f"n{i:07d}"] for i in range(nodes)])
        expected = pagerank.numpy_pagerank(graph, iterations)
        out["runs"].append({"language": language, "seconds": seconds, "seconds_per_job": seconds / len(history),
                            "median_job_ms": median([h["summary"]["millis"] for h in history]),
                            "max_abs_difference_from_numpy": float(np.abs(mine - expected).max()),
                            "largest_rank": float(mine.max()), "sum_of_ranks": float(mine.sum()),
                            "shuffle_records_per_job": history[-1]["summary"]["shuffle_records"],
                            "l1_change": [h["l1_change"] for h in history[1:]]})
        print({k: v for k, v in out["runs"][-1].items() if k != "l1_change"}, flush=True)
    begin = time.perf_counter()
    for _ in range(20):
        pagerank.numpy_pagerank(graph, iterations)
    out["numpy_seconds"] = (time.perf_counter() - begin) / 20
    top = np.argsort(-pagerank.numpy_pagerank(graph, iterations))[:5]
    out["top_pages"] = [int(t) for t in top]
    print("numpy", out["numpy_seconds"], flush=True)
    return out


def scaling(root):
    text = data.write_splits(root / "text", data.text_lines(120000, seed=2, vocabulary_size=20000), 16)
    rows = []
    for workers in (1, 2, 3, 4, 6):
        times = []
        for _ in range(3):
            result = cluster.run(jobs.word_count(text, root / "run", language="python"), workers=workers)
            times.append(result.summary["millis"])
        rows.append({"workers": workers, "median_ms": median(times), "min_ms": min(times), "max_ms": max(times)})
        print(rows[-1], flush=True)
    return rows


def main():
    root = scratch("apps")
    save("apps", {"languages": languages(root), "pagerank": pagerank_experiment(root), "scaling": scaling(root)})


if __name__ == "__main__":
    main()
