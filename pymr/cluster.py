"""Run a job on a coordinator and worker processes on this machine, with faults if asked for."""
from __future__ import annotations

import json
import shutil
import signal
import socket
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COORDINATOR = ROOT / "build" / "mrcoord"
WORKER = ROOT / "build" / "mrworker"


class JobFailed(Exception):
    pass


@dataclass
class Faults:
    crash: float = 0.0                  # each worker dies at each checkpoint with this probability
    stall: float = 0.0                  # each task sleeps `stall_ms` before starting with this probability
    stall_ms: int = 1000
    slow_ms: dict[int, int] = field(default_factory=dict)       # worker slot -> sleep added to every task
    kill_at: list[tuple[float, int]] = field(default_factory=list)   # (seconds after start, worker slot): kill -9
    kill_after_maps: list[tuple[int, int]] = field(default_factory=list)   # (worker slot, n): kill -9 once n of its map tasks were accepted
    respawn: bool = True                # a worker that dies is replaced by a new one (with a new name)
    seed: int = 0


@dataclass
class Result:
    summary: dict
    events: list[dict]
    seconds: float
    workers_started: int


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run(job: dict, workers: int = 3, faults: Faults | None = None, limit: float = 120.0, clean: bool = True) -> Result:
    """Run `job` (a dict in the form of the job file). Returns when the coordinator has exited."""
    faults = faults or Faults()
    work, out = Path(job["work_dir"]), Path(job["out_dir"])
    if clean:
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(out, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    job_file, events_file = work / "job.json", work / "events.jsonl"
    job_file.write_text(json.dumps(job, indent=1))
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    coordinator = subprocess.Popen([str(COORDINATOR), "-job", str(job_file), "-listen", f"127.0.0.1:{port}", "-events", str(events_file),
                                    "-limit", f"{limit}s"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    for _ in range(500):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            if coordinator.poll() is not None:
                raise JobFailed(coordinator.stderr.read().strip())
            time.sleep(0.01)

    started = 0
