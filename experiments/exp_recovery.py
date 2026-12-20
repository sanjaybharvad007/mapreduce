"""Experiments 2 and 3: losing a worker, and a slow worker.  (README, findings 2 and 3)

2. One of three workers is killed at different moments of a job. With local disks its finished map
   output dies with it and has to be produced again; with shared storage it does not.
3. One of three workers is slow in every task. With backup tasks the coordinator starts a second copy
   of whatever is still running when everything else is done.
"""
from common import median, save, scratch

from pymr import cluster, data, jobs, reference

TASK_MS = 120       # every task is padded to at least this, so the job lasts long enough to aim a kill at it


def kill_experiment(root):
    text = data.write_splits(root / "text", data.text_lines(6000, seed=1), 18)
    pad = {0: TASK_MS, 1: TASK_MS, 2: TASK_MS}
    expected = reference.run(jobs.word_count(text, root / "ref", reducers=6))
    base = [cluster.run(jobs.word_count(text, root / "base", reducers=6), workers=3, faults=cluster.Faults(slow_ms=pad)).summary["millis"] for _ in range(3)]
    baseline = median(base)
    rows = []
    for local in (True, False):
        for fraction in (0.15, 0.35, 0.55, 0.70, 0.85):
            times, redone, attempts, same = [], [], [], 0
            for repeat in range(3):
                job = jobs.word_count(text, root / "run", reducers=6, local_disk=local)
                faults = cluster.Faults(slow_ms=pad, kill_at=[(fraction * baseline / 1000, repeat % 3)], respawn=False)
                result = cluster.run(job, workers=3, faults=faults)
                same += reference.read_output(job["out_dir"], 6) == expected
                times.append(result.summary["millis"])
                redone.append(result.summary["map_outputs_lost"])
                attempts.append(result.summary["attempts"])
            rows.append({"storage": "local disks" if local else "shared storage", "killed_at_fraction": fraction,
                         "median_ms": median(times), "median_map_outputs_redone": median(redone), "median_attempts": median(attempts),
                         "identical": same, "runs": 3})
            print(rows[-1], flush=True)
    return {"baseline_ms": baseline, "tasks": 24, "map_tasks": 18, "rows": rows,
            "two_workers_ms": median([cluster.run(jobs.word_count(text, root / "two", reducers=6), workers=2,
                                                  faults=cluster.Faults(slow_ms={0: TASK_MS, 1: TASK_MS})).summary["millis"] for _ in range(3)])}
