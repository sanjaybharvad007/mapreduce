#!/usr/bin/env python3
"""PageRank, reduce: "node<TAB>partial<TAB>targets<TAB>rank" - the sum of the contributions a node received,
its link list carried through, and the rank the map step computed for it (the answer of the previous
iteration, which the driver reads; the next map ignores it).

Contributions are added in the order they arrive. The framework sorts values, so that order - and with it
the rounding of the floating-point sum - is the same in every run.
"""
import sys

out = sys.stdout


def flush(node, partial, targets, rank):
    if node == "!dangling":
        out.write(f"!dangling\t{partial!r}\t\n")
    else:
        out.write(f"{node}\t{partial!r}\t{targets}\t{rank}\n")


current, partial, targets, rank = None, 0.0, "", ""
for line in sys.stdin:
    node, _, value = line.rstrip("\n").partition("\t")
    if node != current:
        if current is not None:
            flush(current, partial, targets, rank)
        current, partial, targets, rank = node, 0.0, "", ""
    if value[0] == "C":
        partial += float(value[1:])
    elif value[0] == "L":
        targets = value[1:]
    else:
        rank = value[1:]
if current is not None:
    flush(current, partial, targets, rank)
