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
