"""A job computed in one process (docs/design.md, "What a correct run is").

No coordinator, no workers, no intermediate files, no combiner: run the map command on every input,
put each record in its partition, sort each partition by key and value, run the reduce command on it.
A cluster run is correct when its part files are byte for byte these, whatever failed along the way.
"""
from __future__ import annotations

import bisect
import os
import subprocess
from pathlib import Path


def fnv1a(key: bytes) -> int:
    h = 0x811C9DC5
    for byte in key:
        h = ((h ^ byte) * 0x01000193) & 0xFFFFFFFF
    return h


def partition(job: dict, key: bytes) -> int:
    if job.get("partitioner", "hash") == "range":
        return bisect.bisect_right([p.encode() for p in job["split_points"]], key)
    return fnv1a(key) % job["reducers"]


def _run(argv: list[str], data: bytes, job: dict, kind: str, task: int) -> bytes:
    env = {**os.environ, **job.get("env", {}), "MR_TASK_KIND": kind, "MR_TASK_ID": str(task), "MR_REDUCERS": str(job["reducers"])}
    return subprocess.run(argv, input=data, capture_output=True, check=True, env=env).stdout


def split(line: bytes) -> tuple[bytes, bytes]:
    key, _, value = line.partition(b"\t")
    return key, value


def run(job: dict) -> list[bytes]:
    """The contents of part-00000, part-00001, ... for this job."""
    parts: list[list[tuple[bytes, bytes]]] = [[] for _ in range(job["reducers"])]
    for task, path in enumerate(job["inputs"]):
        for line in _run(job["map"], Path(path).read_bytes(), job, "map", task).split(b"\n"):
            if line:
                key, value = split(line)
                parts[partition(job, key)].append((key, value))
    out = []
    for task, records in enumerate(parts):
        records.sort()
        data = b"".join(k + b"\t" + v + b"\n" for k, v in records)
        out.append(_run(job["reduce"], data, job, "reduce", task))
    return out


def read_output(out_dir: Path | str, reducers: int) -> list[bytes | None]:
    """The part files a cluster run wrote; None for one that is missing."""
    out = []
    for r in range(reducers):
        path = Path(out_dir) / f"part-{r:05d}"
        out.append(path.read_bytes() if path.exists() else None)
    return out
