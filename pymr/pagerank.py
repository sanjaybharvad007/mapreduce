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
