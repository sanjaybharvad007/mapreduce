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


def worker_loss():
    kill = load("recovery")["kill"]
    fig, ax = plt.subplots(figsize=(6.2, 3.6))
    for storage, color in (("local disks", ORANGE), ("shared storage", BLUE)):
        rows = [r for r in kill["rows"] if r["storage"] == storage]
        xs = [r["killed_at_fraction"] * 100 for r in rows]
        ax.plot(xs, [r["median_map_outputs_redone"] for r in rows], color=color, lw=2, marker="o", ms=6, label=storage)
    ax.set_xlabel("when the worker is killed, % of the undisturbed job's duration")
    ax.set_ylabel("finished map tasks that had to run again")
    ax.set_ylim(-0.4, 7)
    ax.set_title("Losing one of three workers (18 map tasks, 6 reduce tasks)", loc="left", color=INK, fontsize=10.5)
    ax.text(84, 6.25, "local disks", color=ORANGE, ha="right", va="bottom")
    ax.text(84, 0.25, "shared storage", color=BLUE, ha="right", va="bottom")
    finish(fig, "worker_loss.png")


def backup_tasks():
    rows = load("recovery")["backup"]
    situations = list(dict.fromkeys(r["situation"] for r in rows))
    labels = ["no slow\nworker", "one worker\n+1.5 s per task", "one worker\n+4 s per task", "any task stalls 3 s\n(probability 0.1)"]
    fig, ax = plt.subplots(figsize=(6.6, 3.7))
    for offset, backup, color, label in ((-0.2, False, ORANGE, "without backup tasks"), (0.2, True, BLUE, "with backup tasks")):
        values = [next(r for r in rows if r["situation"] == s and r["backup_tasks"] == backup) for s in situations]
        xs = [i + offset for i in range(len(situations))]
        ax.bar(xs, [v["median_ms"] / 1000 for v in values], width=0.36, color=color, label=label)
        for x, v in zip(xs, values):
            ax.plot([x, x], [v["min_ms"] / 1000, v["max_ms"] / 1000], color=INK, lw=1.2)
            ax.text(x, v["max_ms"] / 1000 + 0.15, f"{v['median_ms'] / 1000:.1f}", ha="center", color=INK, fontsize=8.5)
    ax.set_xticks(range(len(situations)), labels)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("job time, seconds")
    ax.set_ylim(0, 9.6)
    ax.legend(loc="upper left")
    ax.set_title("Backup tasks: median of 5 runs, line from fastest to slowest", loc="left", color=INK, fontsize=10.5)
    finish(fig, "backup_tasks.png")


def combiner():
    rows = load("shuffle")["combiner"]
    zipfs = sorted({r["zipf_exponent"] for r in rows})
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.5))
    for ax, key, scale, ylabel in ((axes[0], "shuffle_records", 1000, "records stored by map tasks, thousands"), (axes[1], "median_ms", 1, "job time, ms")):
        for offset, combine, color, label in ((-0.2, False, ORANGE, "no combiner"), (0.2, True, BLUE, "combiner")):
            values = [next(r for r in rows if r["zipf_exponent"] == z and r["combiner"] == combine)[key] / scale for z in zipfs]
            xs = [i + offset for i in range(len(zipfs))]
            ax.bar(xs, values, width=0.36, color=color, label=label)
            for x, v in zip(xs, values):
                ax.text(x, v, f"{v:.0f}", ha="center", va="bottom", color=INK, fontsize=8.5)
        ax.set_xticks(range(len(zipfs)), [f"{z}" for z in zipfs])
        ax.set_xlabel("Zipf exponent of the word frequencies")
        ax.set_ylabel(ylabel)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylim(0, 900)
    axes[1].set_ylim(0, 720)
    axes[0].legend(loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.0))
    axes[0].set_title("Far fewer records cross the shuffle ...", loc="left", color=INK, fontsize=10.5)
    axes[1].set_title("... but on one machine the job is no faster", loc="left", color=INK, fontsize=10.5)
    fig.tight_layout()
    finish(fig, "combiner.png")


def partitioner():
    data = load("shuffle")["partitioner"]
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.6))
    ax = axes[0]
    skews = sorted({r["skew"] for r in data["schemes"]})
    schemes = list(dict.fromkeys(r["scheme"] for r in data["schemes"]))
    names = ["hash", "range: even split", "range: sampled"]
    for i, (scheme, color) in enumerate(zip(schemes, (AQUA, ORANGE, BLUE))):
        values = [next(r for r in data["schemes"] if r["scheme"] == scheme and r["skew"] == s)["largest_share"] * 100 for s in skews]
        xs = [j + (i - 1) * 0.26 for j in range(len(skews))]
        ax.bar(xs, values, width=0.24, color=color, label=names[i])
        for x, v in zip(xs, values):
            ax.text(x, v + 0.8, f"{v:.0f}", ha="center", color=INK, fontsize=8.5)
    ax.axhline(12.5, color=MUTED, lw=1, ls="--", label="an even share (12.5%)")
    ax.set_xticks(range(len(skews)), ["uniform keys", "skew 0.15", "skew 0.3"])
    ax.set_ylabel("largest reduce task, % of all records")
    ax.set_ylim(0, 72)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left")
    ax.set_title("Sorting 80,000 records into 8 parts", loc="left", color=INK, fontsize=10.5)
    ax = axes[1]
    rows = data["sample_size"]
    ax.plot([r["sample"] for r in rows], [r["median_largest_share"] * 100 for r in rows], color=BLUE, lw=2, marker="o", ms=6, label="median of 20 samples")
    ax.plot([r["sample"] for r in rows], [r["worst_largest_share"] * 100 for r in rows], color=ORANGE, lw=2, marker="o", ms=6, label="worst of 20")
    ax.axhline(12.5, color=MUTED, lw=1, ls="--")
    ax.set_xscale("log")
    ax.set_ylim(0, 40)
    ax.set_xlabel("keys sampled to choose the split points")
    ax.set_ylabel("largest reduce task, % of all records")
    ax.legend(loc="upper right")
    ax.set_title("How large a sample (skew 0.3)", loc="left", color=INK, fontsize=10.5)
    fig.tight_layout()
    finish(fig, "partitioner.png")


def languages():
    data = load("apps")["languages"]
    order = ["rust", "cpp", "python", "typescript", "java"]
    names = {"rust": "Rust", "cpp": "C++", "python": "Python", "typescript": "TypeScript\n(Node)", "java": "Java"}
    fig, ax = plt.subplots(figsize=(6.6, 3.6))
    for offset, splits, color in ((-0.2, 4, BLUE), (0.2, 32, ORANGE)):
        values = [next(r for r in data["rows"] if r["language"] == lang and r["splits"] == splits)["megabytes_per_second"] for lang in order]
        xs = [i + offset for i in range(len(order))]
        ax.bar(xs, values, width=0.36, color=color, label=f"{splits} input splits ({'3.8' if splits == 4 else '0.48'} MB each)")
        for x, v in zip(xs, values):
            ax.text(x, v + 0.3, f"{v:.1f}", ha="center", color=INK, fontsize=8.5)
    ax.set_xticks(range(len(order)), [names[lang] for lang in order])
    ax.set_ylabel("megabytes of text per second")
    ax.set_ylim(0, 23)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right")
    ax.set_title("Word count of 15.3 MB in five languages, same output bytes", loc="left", color=INK, fontsize=10.5)
    finish(fig, "languages.png")


def pagerank():
    data = load("apps")["pagerank"]
    change = data["runs"][0]["l1_change"]
    fig, ax = plt.subplots(figsize=(6.0, 3.5))
    ax.plot(range(1, len(change) + 1), change, color=BLUE, lw=2, marker="o", ms=5)
    ax.plot(range(1, len(change) + 1), [change[0] * 0.85 ** k for k in range(len(change))], color=MUTED, lw=1, ls="--")
    ax.text(12.5, change[0] * 0.85 ** 10.2, "0.85 per step", color=MUTED, fontsize=8.5)
    ax.set_yscale("log")
    ax.set_xticks(range(2, len(change) + 1, 2))
    ax.set_xlabel("power-iteration step (one MapReduce job each)")
    ax.set_ylabel("L1 change of the rank vector")
    ax.set_title(f"PageRank, {data['nodes']:,} pages and {data['edges']:,} links", loc="left", color=INK, fontsize=10.5)
    finish(fig, "pagerank.png")


def scaling():
    rows = load("apps")["scaling"]
    fig, ax = plt.subplots(figsize=(5.6, 3.4))
    ax.bar(range(len(rows)), [r["median_ms"] / 1000 for r in rows], color=BLUE, width=0.55)
    for i, r in enumerate(rows):
        ax.plot([i, i], [r["min_ms"] / 1000, r["max_ms"] / 1000], color=INK, lw=1.2)
        ax.text(i, r["max_ms"] / 1000 + 0.1, f"{r['median_ms'] / 1000:.2f}", ha="center", color=INK, fontsize=8.5)
    ax.set_xticks(range(len(rows)), [str(r["workers"]) for r in rows])
    ax.set_xlabel("worker processes (the machine has two cores)")
    ax.set_ylabel("job time, seconds")
    ax.set_ylim(0, 5)
    ax.grid(axis="x", visible=False)
    ax.set_title("Word count, 16 map tasks", loc="left", color=INK, fontsize=10.5)
    finish(fig, "scaling.png")


if __name__ == "__main__":
    for draw in (crash_cost, worker_loss, backup_tasks, combiner, partitioner, languages, pagerank, scaling):
        draw()
