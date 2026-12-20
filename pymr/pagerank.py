"""PageRank as a chain of MapReduce jobs, and the same iteration in NumPy (docs/pagerank.md)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import cluster, jobs, reference


def write_graph(directory: Path | str, graph: dict[int, list[int]], splits: int) -> list[str]:
    """The input of the first iteration: "node<TAB>0<TAB>targets" lines in `splits` files."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    lines = [f"n{node:07d}\t0\t{','.join(f'n{t:07d}' for t in targets)}\n" for node, targets in sorted(graph.items())]
    paths = []
    per = -(-len(lines) // splits)
    for i in range(splits):
        path = directory / f"graph-{i:03d}.txt"
        path.write_text("".join(lines[i * per:(i + 1) * per]))
        paths.append(str(path))
    return paths


def read_iteration(parts: list[bytes]) -> tuple[dict[str, float], float]:
    """From one iteration's output: the rank of every node as that iteration's map step computed it,
    and the dangling mass the next iteration needs."""
    ranks, dangling = {}, 0.0
    for part in parts:
        for line in part.decode().splitlines():
            fields = line.split("\t")
            if fields[0] == "!dangling":
                dangling = float(fields[1])
            else:
                ranks[fields[0]] = float(fields[3])
    return ranks, dangling


def iteration_job(inputs: list[str], scratch: Path, nodes: int, damping: float, dangling: float, first: bool,
                  reducers: int, language: str = "python", **options) -> dict:
    map_command, reduce_command = jobs.PAGERANK[language]
    env = {"MR_NODES": str(nodes), "MR_DAMPING": repr(damping), "MR_DANGLING": repr(dangling), "MR_FIRST": "1" if first else "0"}
    return jobs.base(f"pagerank-{language}", inputs, scratch, reducers, map=map_command, reduce=reduce_command, env=env, **options)


def run(graph_inputs: list[str], scratch: Path | str, nodes: int, iterations: int, damping: float = 0.85, reducers: int = 4,
        workers: int = 3, faults: cluster.Faults | None = None, language: str = "python", on_cluster: bool = True,
        tolerance: float | None = None, **options):
    """Run PageRank. Iteration k's output is iteration k+1's input, one map task per part file.

    Returns (ranks, history): `ranks` is node -> rank after the last completed power-iteration step and
    `history` has one entry per job with the L1 change of the ranks and the cluster summary. Job k
    reports the ranks after k-1 steps, so `iterations` steps take iterations + 1 jobs. With `tolerance`
    the chain stops as soon as the L1 change falls below it.
    """
    scratch = Path(scratch)
    inputs, dangling, previous, history = graph_inputs, 0.0, None, []
    ranks: dict[str, float] = {}
    for k in range(iterations + 1):
        job = iteration_job(inputs, scratch / f"iter-{k:02d}", nodes, damping, dangling, k == 0, reducers, language, **options)
        if on_cluster:
            result = cluster.run(job, workers=workers, faults=faults)
            parts = reference.read_output(job["out_dir"], reducers)
            summary = result.summary
        else:
            parts = reference.run(job)
            out = Path(job["out_dir"])
            out.mkdir(parents=True, exist_ok=True)
            for r, data in enumerate(parts):
                (out / f"part-{r:05d}").write_bytes(data)
            summary = {}
        ranks, dangling = read_iteration(parts)
        change = None if previous is None else sum(abs(ranks[n] - previous[n]) for n in ranks)
        history.append({"job": k, "steps": k, "l1_change": change, "dangling": dangling, "summary": summary})
        previous = ranks
        inputs = [str(Path(job["out_dir"]) / f"part-{r:05d}") for r in range(reducers)]
        if tolerance is not None and change is not None and change < tolerance:
            break
    return ranks, history


def numpy_pagerank(graph: dict[int, list[int]], iterations: int, damping: float = 0.85) -> np.ndarray:
    """`iterations` steps of the power iteration from the uniform vector; dangling mass spread evenly."""
    n = len(graph)
    sources = np.array([s for s, targets in graph.items() for _ in targets], dtype=np.int64)
    targets = np.array([t for ts in graph.values() for t in ts], dtype=np.int64)
    degree = np.array([len(graph[i]) for i in range(n)], dtype=np.float64)
    is_dangling = degree == 0
    rank = np.full(n, 1.0 / n)
    for _ in range(iterations):
        share = np.divide(rank, degree, out=np.zeros(n), where=~is_dangling)
        partial = np.bincount(targets, weights=share[sources], minlength=n)
        rank = (1.0 - damping) / n + damping * (partial + rank[is_dangling].sum() / n)
    return rank
