#!/usr/bin/env python3
"""PageRank, map (docs/pagerank.md).

An input line is "node<TAB>partial<TAB>targets" (a fourth field, if any, is ignored): `partial` is the sum of what the pages linking to `node`
sent it in the previous iteration, `targets` its outgoing links, comma-separated. From the environment:
MR_NODES (N), MR_DAMPING (d) and MR_DANGLING (the rank that pages without links held last time, which is
spread over all pages). The rank is r = (1-d)/N + d (partial + dangling/N); when MR_FIRST is set the
input holds no partial sums yet and r = 1/N.

Emits, per node: its link list ("L..."), r/len(targets) to every target ("C..."), its own rank for the
record ("R..."), and under the key "!dangling" its rank if it has no links.
"""
import os
import sys

nodes = int(os.environ["MR_NODES"])
damping = float(os.environ["MR_DAMPING"])
dangling = float(os.environ.get("MR_DANGLING", "0"))
first = os.environ.get("MR_FIRST") == "1"

out = sys.stdout
for line in sys.stdin:
    node, partial, targets = line.rstrip("\n").split("\t")[:3]
    if node == "!dangling":
        continue
    rank = 1.0 / nodes if first else (1.0 - damping) / nodes + damping * (float(partial) + dangling / nodes)
    out.write(f"{node}\tL{targets}\n{node}\tR{rank!r}\n")
    if targets:
        links = targets.split(",")
        share = repr(rank / len(links))
        for target in links:
            out.write(f"{target}\tC{share}\n")
    else:
        out.write(f"!dangling\tC{rank!r}\n")
