"""Experiments 2 and 3: losing a worker, and a slow worker.  (README, findings 2 and 3)

2. One of three workers is killed at different moments of a job. With local disks its finished map
   output dies with it and has to be produced again; with shared storage it does not.
3. One of three workers is slow in every task. With backup tasks the coordinator starts a second copy
   of whatever is still running when everything else is done.
"""
from common import median, save, scratch

from pymr import cluster, data, jobs, reference

TASK_MS = 120       # every task is padded to at least this, so the job lasts long enough to aim a kill at it
