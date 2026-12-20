"""Shared by the experiment scripts."""
from __future__ import annotations

import json
import shutil
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
RESULTS = ROOT / "results"
SCRATCH = ROOT / "artifacts" / "experiments"
