# Design

This is the system of Dean and Ghemawat's MapReduce paper (OSDI 2004), built small enough to read in an
afternoon and tested hard enough to trust. This page says what each part does and why.

## The contract with an application

An application is two commands (and optionally a third):

| Command | Reads on standard input | Writes on standard output |
|---|---|---|
| map | one input split, as is | `key<TAB>value` lines, any number, any order |
| reduce | all records of one partition, sorted by key and then by value | output lines, as is |
| combine (optional) | the records one map task produced for one partition, sorted | `key<TAB>value` lines |

Commands rather than functions for one reason: the framework is in Go and the applications in this
repository are in Python, C++, Rust, Java and TypeScript. The price is a process start per task, which
finding 6 in the README measures.

A command must be **deterministic**: the same input must give the same bytes. Everything the framework
promises about failures rests on that, exactly as in the paper (section 3.3). A combiner must also be
safe to apply zero or more times, which in practice means the reduce function is associative and
commutative, as addition is.

## What a correct run is

`pymr/reference.py` runs a job in one process: map every split, put each record in its partition, sort
every partition by key and then value, run reduce on it. No scheduling, no files, no combiner.

A run on the cluster is correct when its output files are **byte for byte** those of the reference.
That is a stronger statement than "the counts are right", and it is checked after every experiment run
and in most tests. Three decisions make it possible:

1. **Values are sorted, not only keys.** With keys alone, the order of a key's values would depend on
   which map task's file the merge reads first, and a reduce function that looks at order (the inverted
   index, a floating-point sum) would give different bytes on different runs.
2. **Partitioning is a pure function of the key**: FNV-1a modulo the number of reduce tasks, or a binary
   search in the split points. The Go and Python implementations are tested against the same vectors.
3. **A task's output is the same whoever produces it**, so it does not matter which attempt wins.
