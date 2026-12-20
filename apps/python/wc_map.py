#!/usr/bin/env python3
"""Word count, map: one "word<TAB>1" line per word.

A word is a run of ASCII letters and digits, lower-cased; every other byte separates words. The input is
handled as bytes, so that all five implementations of this program agree whatever the text contains.
"""
import re
import sys

WORD = re.compile(rb"[A-Za-z0-9]+")

out = sys.stdout.buffer
for line in sys.stdin.buffer:
    for word in WORD.findall(line):
        out.write(word.lower() + b"\t1\n")
