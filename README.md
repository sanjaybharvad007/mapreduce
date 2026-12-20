# MapReduce from scratch: fault tolerance, backup tasks and PageRank, checked byte for byte

A working implementation of the system in Dean and Ghemawat's *MapReduce: Simplified Data Processing on
Large Clusters* (OSDI 2004): a coordinator, workers, re-execution after failures, backup tasks for
stragglers, combiners, hash and range partitioning. The framework is in Go; the applications that run
on it are in Python, C++, Rust, Java and TypeScript.

The point of the project is one claim and the evidence for it:

> **Whatever fails, the output files are byte for byte what a single process would have written.**

139 measured runs, with 276 worker processes dying in the middle of them, produced no exception.

Everything ran on one machine with two cores. Workers are processes, "the network" is HTTP on
localhost, and "a machine's local disk" is a directory that is deleted when its worker is declared
lost. Nothing here was run on a real cluster, and the README says so wherever it matters.

## Results in one table

| Question | Answer measured here |
|---|---|
| Do failures change the output? | No: 139 of 139 runs identical to the reference, across five applications |
| What does a lost worker cost? | With local disks, up to 6 of 18 finished map tasks run again; with shared storage, none |
| Do backup tasks help? | One slow worker: 8.1 s without, 1.3 s with. No slow worker: no difference (1.1 s both) |
| Does the combiner help? | It removes 79 to 98% of shuffled records, and on one machine the job is not faster |
| Does the partitioner matter? | An even split of skewed keys puts 59% of records in one of 8 tasks; sampled split points, 14% |
| Does the language matter? | Rust 19.2 MB/s, Java 6.6 MB/s on large splits; 13.7 against 1.9 on small ones |
| Is MapReduce a good way to compute PageRank? | Same ranks as NumPy to 1.7e-16, about 550 times slower at this size |
| Do more workers than cores help? | No: 2.05 s with two workers, 2.06 s with six |

## Contents

1. [Technologies](#technologies)
2. [Quick start](#quick-start)
3. [How it works](#how-it-works)
4. [Findings](#findings)
5. [What did not work](#what-did-not-work)
6. [Limitations](#limitations)
7. [What was not run](#what-was-not-run)
8. [Reproducing the results](#reproducing-the-results)
9. [Repository layout](#repository-layout)
10. [Testing](#testing)
11. [References](#references)
