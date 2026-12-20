#!/usr/bin/env python3
"""Distributed grep, map: emit the lines that contain the regular expression in MR_PATTERN.

The key is "<task>:<line number>", zero-padded, so that the output is in input order; the reduce step is `cat`.
"""
import os
import re
import sys

pattern = re.compile(os.environ["MR_PATTERN"].encode())
task = int(os.environ.get("MR_TASK_ID", "0"))
out = sys.stdout.buffer
for number, line in enumerate(sys.stdin.buffer):
    if pattern.search(line):
        out.write(b"%05d:%07d\t" % (task, number) + line.rstrip(b"\n").replace(b"\t", b" ") + b"\n")
