"""Draw results/figures/*.png from results/*.json."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from common import RESULTS, load

BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
FIGURES = RESULTS / "figures"

plt.rcParams.update({"font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                     "axes.axisbelow": True, "figure.dpi": 140, "savefig.bbox": "tight", "legend.frameon": False})


def finish(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / name)
    plt.close(fig)
    print("wrote", name)


def crash_cost():
    cost = load("faults")["cost"]
    fig, ax = plt.subplots(figsize=(6.2, 3.6))
    x = range(len(cost))
    ax.bar(x, [c["median_ms"] / 1000 for c in cost], color=BLUE, width=0.55)
    for i, c in enumerate(cost):
        ax.plot([i, i], [c["min_ms"] / 1000, c["max_ms"] / 1000], color=INK, lw=1.2)
        ax.text(i, c["max_ms"] / 1000 * 1.15, f"{c['median_attempts']:.0f} attempts", ha="center", color=MUTED, fontsize=8.5)
    ax.set_xticks(list(x), [f"{c['crash_probability']:.2f}".rstrip("0").rstrip(".") if c["crash_probability"] else "0" for c in cost])
    ax.set_yscale("log")
    ax.set_ylim(0.4, 150)
    ax.grid(axis="x", visible=False)
    ax.set_xlabel("probability that a worker dies at each of the six checkpoints in a task")
    ax.set_ylabel("job time, seconds (log scale)")
    ax.set_title("Word count, 16 tasks: every run still gives the reference output", loc="left", color=INK, fontsize=10.5)
    ax.text(0.01, 0.93, "bar: median of 5 runs   line: fastest to slowest", transform=ax.transAxes, color=MUTED, fontsize=8.5)
    finish(fig, "crash_cost.png")
