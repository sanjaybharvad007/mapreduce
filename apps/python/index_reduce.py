#!/usr/bin/env python3
"""Inverted index, reduce: "word<TAB>document:count,document:count,..." with the documents in sorted order.

The framework sorts values as well as keys, so equal documents are adjacent and already in order.
"""
import sys

out = sys.stdout.buffer


def flush(word, postings):
    out.write(word + b"\t" + b",".join(doc + b":" + str(n).encode() for doc, n in postings) + b"\n")


current, postings = None, []
for line in sys.stdin.buffer:
    word, _, document = line.rstrip(b"\n").partition(b"\t")
    if word != current:
        if current is not None:
            flush(current, postings)
        current, postings = word, []
    if postings and postings[-1][0] == document:
        postings[-1][1] += 1
    else:
        postings.append([document, 1])
if current is not None:
    flush(current, postings)
