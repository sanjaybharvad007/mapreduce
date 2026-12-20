"""Experiments 4 and 5: what crosses from map to reduce.  (README, findings 4 and 5)

4. The combiner: word count with and without it, on text of different skew.
5. The partitioner: a sort of skewed keys with hash partitioning, an even split of the alphabet, and
   split points taken from a sample of the keys; then the effect of the sample size.
"""
import collections

from common import median, save, scratch

from pymr import cluster, data, jobs, reference


def combiner(root):
    rows = []
    for zipf in (0.6, 1.1, 1.6):
        text = data.write_splits(root / f"text-{zipf}", data.text_lines(60000, seed=1, vocabulary_size=20000, zipf=zipf), 8)
        outputs = {}
        for combine in (False, True):
            times, summary = [], None
            for _ in range(3):
                job = jobs.word_count(text, root / "run", language="cpp", combine=combine)
                result = cluster.run(job, workers=2)
                times.append(result.summary["millis"])
                summary = result.summary
            outputs[combine] = reference.read_output(job["out_dir"], 4)
            rows.append({"zipf_exponent": zipf, "combiner": combine, "map_records": summary["map_records_emitted"],
                         "shuffle_records": summary["shuffle_records"], "shuffle_bytes": summary["shuffle_bytes"],
                         "median_ms": median(times), "output_records": summary["output_records"]})
            print(rows[-1], flush=True)
        assert outputs[False] == outputs[True]
    return rows


def partitioner(root):
    reducers = 8
    out = {"schemes": [], "sample_size": []}
    for skew in (0.0, 0.15, 0.3):
        records = data.sort_records(80000, seed=2, skew=skew)
        inputs = data.write_splits(root / f"sort-{skew}", records, 8)
        schemes = {"hash": None, "range, even split of the alphabet": jobs.uniform_split_points(reducers),
                   "range, split points from a sample of 2000": jobs.sample_split_points(inputs, reducers, sample=2000)}
        for name, points in schemes.items():
            if points is None:
                job = jobs.base("sort-hash", inputs, root / "run", reducers, map=["cat"], reduce=["cat"])
            else:
                job = jobs.sort(inputs, root / "run", reducers=reducers, split_points=points)
            result = cluster.run(job, workers=2)
            parts = reference.read_output(job["out_dir"], reducers)
            sizes = [p.count(b"\n") for p in parts]
            reduce_ms = sorted(e["stats"]["total_millis"] for e in result.events if e["event"] == "done" and e.get("kind") == "reduce")
            globally_sorted = b"".join(parts).decode().splitlines() == sorted(records)
            out["schemes"].append({"skew": skew, "scheme": name, "largest_share": max(sizes) / len(records), "ideal_share": 1 / reducers,
                                   "sizes": sizes, "slowest_reduce_ms": reduce_ms[-1], "median_reduce_ms": reduce_ms[len(reduce_ms) // 2],
                                   "output_is_globally_sorted": globally_sorted, "job_ms": result.summary["millis"]})
            print({k: v for k, v in out["schemes"][-1].items() if k != "sizes"}, flush=True)
    # How large a sample does the range partitioner need?  Partition sizes computed directly: no cluster needed.
    records = data.sort_records(80000, seed=2, skew=0.3)
    inputs = data.write_splits(root / "sample", records, 8)
    keys = [r.split("\t")[0].encode() for r in records]
    for sample in (20, 50, 100, 300, 1000, 3000, 10000):
        shares = []
        for seed in range(20):
            job = {"partitioner": "range", "split_points": jobs.sample_split_points(inputs, reducers, sample=sample, seed=seed), "reducers": reducers}
            counts = collections.Counter(reference.partition(job, k) for k in keys)
            shares.append(max(counts.values()) / len(keys))
        out["sample_size"].append({"sample": sample, "median_largest_share": median(shares), "worst_largest_share": max(shares), "ideal_share": 1 / reducers})
        print(out["sample_size"][-1], flush=True)
    return out


def main():
    root = scratch("shuffle")
    save("shuffle", {"combiner": combiner(root), "partitioner": partitioner(root)})


if __name__ == "__main__":
    main()
