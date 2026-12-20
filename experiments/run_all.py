"""Run every experiment and draw the figures. About 15 minutes on two cores."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for script in ("exp_faults.py", "exp_recovery.py", "exp_shuffle.py", "exp_apps.py", "make_figures.py"):
    print(f"== {script}", flush=True)
    subprocess.run([sys.executable, str(HERE / script)], check=True, cwd=HERE)
