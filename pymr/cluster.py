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
