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
