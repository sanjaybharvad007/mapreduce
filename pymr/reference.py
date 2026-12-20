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
