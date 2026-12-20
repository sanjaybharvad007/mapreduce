#!/usr/bin/env python3
"""Word count, reduce (and combine): add up the counts of each word.

The lines arrive sorted by key, so all lines of a word are together and one running total is enough.
Because the output has the same form as the input, the same program serves as the combiner.
"""
import sys

out = sys.stdout.buffer
current, total = None, 0
for line in sys.stdin.buffer:
    key, _, value = line.rstrip(b"\n").partition(b"\t")
    if key != current:
        if current is not None:
            out.write(current + b"\t" + str(total).encode() + b"\n")
        current, total = key, 0
    total += int(value)
if current is not None:
    out.write(current + b"\t" + str(total).encode() + b"\n")
