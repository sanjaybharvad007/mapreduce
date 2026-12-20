"""Job descriptions: the commands of every application, in every language it is written in."""
from __future__ import annotations

import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPS = ROOT / "apps"
BUILD = ROOT / "build"

WORD_COUNT = {      # language -> (map command, reduce command)
    "python": ([str(APPS / "python/wc_map.py")], [str(APPS / "python/wc_reduce.py")]),
    "cpp": ([str(BUILD / "wc_map_cpp")], [str(BUILD / "wc_reduce_cpp")]),
    "rust": ([str(BUILD / "wc_map_rust")], [str(BUILD / "wc_reduce_rust")]),
    "java": (["java", "-Xshare:auto", "-XX:TieredStopAtLevel=1", "-cp", str(BUILD / "java"), "WcMap"],
             ["java", "-Xshare:auto", "-XX:TieredStopAtLevel=1", "-cp", str(BUILD / "java"), "WcReduce"]),
    "typescript": (["node", str(APPS / "typescript/wc_map.ts")], ["node", str(APPS / "typescript/wc_reduce.ts")]),
}

PAGERANK = {
    "python": ([str(APPS / "python/pr_map.py")], [str(APPS / "python/pr_reduce.py")]),
    "rust": ([str(BUILD / "pr_map_rust")], [str(BUILD / "pr_reduce_rust")]),
}


def base(name: str, inputs: list[str], scratch: Path | str, reducers: int, **options) -> dict:
    scratch = Path(scratch).resolve()
    job = {"name": name, "inputs": [str(Path(p).resolve()) for p in inputs], "reducers": reducers,
           "work_dir": str(scratch / "work"), "out_dir": str(scratch / "out"),
           "worker_timeout_ms": 600, "task_timeout_ms": 60000, "backup": False, "local_disk": True}
    job.update(options)
    return job


def word_count(inputs, scratch, reducers=4, language="python", combine=True, **options) -> dict:
    map_command, reduce_command = WORD_COUNT[language]
    job = base(f"wordcount-{language}", inputs, scratch, reducers, map=map_command, reduce=reduce_command, **options)
    if combine:
        job["combine"] = reduce_command
    return job


def inverted_index(inputs, scratch, reducers=4, **options) -> dict:
    return base("inverted-index", inputs, scratch, reducers, map=[str(APPS / "python/index_map.py")],
                reduce=[str(APPS / "python/index_reduce.py")], **options)


def grep(inputs, scratch, pattern: str, **options) -> dict:
    return base("grep", inputs, scratch, 1, map=[str(APPS / "python/grep_map.py")], reduce=["cat"], env={"MR_PATTERN": pattern}, **options)


def sample_split_points(inputs: list[str], reducers: int, sample: int = 2000, seed: int = 0) -> list[str]:
    """Split points for a range partitioner, from a random sample of the keys: the (i/R)-quantiles of the
    sample. With them every reduce task gets about the same number of records, whatever the key distribution."""
    rng = random.Random(seed)
    keys = []
    for path in inputs:
        with open(path) as f:
            keys.extend(line.split("\t", 1)[0].rstrip("\n") for line in f)
    picked = sorted(rng.sample(keys, min(sample, len(keys))))
    return [picked[len(picked) * i // reducers] for i in range(1, reducers)]


def uniform_split_points(reducers: int) -> list[str]:
    """Split points that divide the alphabet evenly: right only if the keys are spread evenly."""
    return [chr(ord("a") + 26 * i // reducers) for i in range(1, reducers)]


def sort(inputs, scratch, reducers=4, split_points: list[str] | None = None, **options) -> dict:
    """A distributed sort: the map and reduce steps are the identity; the framework's partitioning and
    merging do the work. With a range partitioner the part files, read in order, are the sorted data."""
    points = split_points if split_points is not None else sample_split_points(inputs, reducers)
    return base("sort", inputs, scratch, reducers, map=["cat"], reduce=["cat"], partitioner="range", split_points=points, **options)
