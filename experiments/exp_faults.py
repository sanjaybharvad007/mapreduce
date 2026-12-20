"""Experiment 1: does anything that fails change the output?  (README, finding 1)

Four applications, each run many times with workers that die at random points and with workers killed
from outside; every run's output files are compared, byte for byte, with the single-process reference.
Then word count at increasing crash rates, to see what the failures cost.
"""
from common import median, save, scratch

from pymr import analysis, cluster, data, jobs, pagerank, reference

SEEDS = 12


def applications(root):
    text = data.write_splits(root / "text", data.text_lines(6000, seed=1), 8)
    docs = data.write_splits(root / "docs", data.documents(1200, seed=2), 8)
    records = data.sort_records(12000, seed=3, skew=0.2)
    sort_in = data.write_splits(root / "sort", records, 8)
    return {
        "word count (combiner)": lambda s: jobs.word_count(text, s, reducers=4),
        "inverted index": lambda s: jobs.inverted_index(docs, s, reducers=4),
        "sort (range partitioner)": lambda s: jobs.sort(sort_in, s, reducers=4),
        "grep": lambda s: jobs.grep(text, s, pattern="kato|mira"),
    }
