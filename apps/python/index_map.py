#!/usr/bin/env python3
"""Inverted index, map: input lines are "document<TAB>text"; emit "word<TAB>document" for every occurrence."""
import re
import sys

WORD = re.compile(rb"[A-Za-z0-9]+")

out = sys.stdout.buffer
for line in sys.stdin.buffer:
    document, _, text = line.rstrip(b"\n").partition(b"\t")
    for word in WORD.findall(text):
        out.write(word.lower() + b"\t" + document + b"\n")
