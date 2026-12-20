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
