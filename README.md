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

## Technologies

All of these ran; the numbers in this README come from them.

| Technology | Used for | Where |
|---|---|---|
| Go 1.24 | coordinator, worker, merge, fault injection | `framework/` |
| Go `net/http`, `encoding/json` | the worker-coordinator protocol | `framework/mr/coordinator.go` |
| Go `container/heap` | k-way merge of sorted map output | `framework/mr/records.go` |
| Python 3 | reference implementation, cluster harness, applications, experiments | `pymr/`, `apps/python/` |
| C++17 | word count | `apps/cpp/` |
| Rust | word count, PageRank | `apps/rust/` |
| Java 21 | word count | `apps/java/` |
| TypeScript on Node 22 | word count | `apps/typescript/` |
| SQL on DuckDB | queries over the scheduler's event log | `sql/events.sql` |
| NumPy | PageRank baseline, data generation | `pymr/pagerank.py`, `pymr/data.py` |
| pandas | event log tables | `pymr/analysis.py` |
| pytest, `go test` | tests | `tests/`, `framework/mr/*_test.go` |
| matplotlib | figures | `experiments/make_figures.py` |
| Make, Bash | build, by-hand demo | `Makefile`, `scripts/wordcount.sh` |

Written but **not run**: the GitHub Actions workflow in `.github/workflows/ci.yml`.

## Quick start

```bash
pip install -r requirements.txt
make build          # Go, C++, Rust and Java programs into build/
make test           # 15 Go tests, 35 pytest tests
scripts/wordcount.sh README.md docs/*.md     # a coordinator and three workers, started by hand
```

From Python:

```python
from pymr import cluster, data, jobs, reference

inputs = data.write_splits("artifacts/demo/in", data.text_lines(5000, seed=1), 8)
job = jobs.word_count(inputs, "artifacts/demo", reducers=4, language="rust", backup=True)
result = cluster.run(job, workers=3, faults=cluster.Faults(crash=0.04, seed=7))
assert reference.read_output(job["out_dir"], 4) == reference.run(job)
print(result.summary)
```

## How it works

`docs/design.md` has the full account; `docs/protocol.md` the messages and the job file.

**An application is two commands.** Map reads an input split and writes `key<TAB>value` lines. Reduce
reads the lines of one partition, sorted, and writes output. Because they are commands and not
functions, the same framework runs word count written in five languages.

**The coordinator** hands out map tasks, then reduce tasks. A worker that stops sending heartbeats is
declared lost: the tasks it was running go back in the queue, and so do the map tasks it had already
*finished*, because their output was on its disk. A task whose command fails four times fails the job.

**Backup tasks.** When nothing is left to start, the task that has been running longest gets a second
copy on another worker, if it has run more than twice the median of the tasks already finished. The
first copy to report wins.

**Atomic commit by rename.** A map task writes into a temporary directory and renames it; a reduce task
writes a temporary file and renames it onto `part-NNNNN`. A worker that dies leaves nothing that looks
finished.

**Determinism.** Records are sorted by key *and value* before reduce sees them, and partitioning is a
pure function of the key, so the output is a function of the input alone. That is what makes the
central claim testable: `pymr/reference.py` computes the job in one process and every cluster run is
compared with it byte for byte.

**Fault injection.** Workers can be told to die at each of six checkpoints in a task with a given
probability, to stall, or to be slow; the test harness can also `kill -9` them at chosen moments.

## Findings

### 1. No failure changed a single byte of output

Five applications, each run with no faults, with workers dying at random checkpoints (probability 0.04
at each), and with two workers killed by `kill -9` at varying moments.

| Application | Runs | Identical to reference | Workers that died |
|---|---|---|---|
| word count with combiner | 27 | 27 | 56 |
| inverted index | 27 | 27 | 57 |
| sort with range partitioner | 27 | 27 | 66 |
| grep | 27 | 27 | 53 |
| PageRank, 4 chained jobs | 6 | 6 | 44 |
| word count at five crash rates (below) | 25 | 25 | not in the total |

For PageRank "identical" means the ranks are equal as floating-point numbers, not close: the order of
every sum is fixed by the sort (`docs/pagerank.md`).

Failures cost time, and the cost is far from linear:

![Job time against crash probability](results/figures/crash_cost.png)

At a crash probability of 0.05 the median job took 2.2 s instead of 0.68 s and needed 28 attempts for
16 tasks. At 0.10 it took 20 s and 204 attempts, and 77% of all attempt time went into attempts whose
result was never used. Two things compound: with six checkpoints a task attempt survives with
probability 0.9^6 = 53%, and every worker that dies takes its finished map output with it, so earlier
work is redone as well. Each death also costs the 0.6 s it takes to notice.

### 2. With local disks, a late failure is more expensive than an early one

One of three workers is killed and not replaced.

![Map tasks re-executed after a worker is lost](results/figures/worker_loss.png)

Killed 15% of the way through, the lost worker had finished one map task that had to run again; killed
at 85%, six of the 18. With shared storage for intermediate files the number is zero at every point.
Job time rose from 1.95 s undisturbed to between 2.6 and 3.1 s with local disks, against 2.1 to 2.6 s
with shared storage; running the whole job on two workers from the start took 2.5 s. The output was
identical in all 30 runs.

### 3. Backup tasks turn a slow machine from a disaster into a non-event

![Backup tasks](results/figures/backup_tasks.png)

| Situation | Without backup tasks | With |
|---|---|---|
| no slow worker | 1.11 s | 1.11 s |
| one worker 1.5 s slower in every task | 3.14 s | 1.09 s |
| one worker 4 s slower in every task | 8.14 s | 1.27 s |
| any task stalls 3 s with probability 0.1 | 4.03 s | 1.44 s |

Medians of five runs. Without backups the job waits for the slow worker twice, once in each phase,
which is why the first column is close to twice the per-task delay. In the median run one backup task
was started and it won. The paper reports 44% longer for its sort benchmark without backup tasks; the
effect here is larger because one of three workers is slow, not a few of 1,800.

### 4. The combiner shrinks the shuffle by up to 98%, and the job is not faster for it

![Combiner](results/figures/combiner.png)

Word count of 720,000 words. The combiner cut the records stored by map tasks to 149,000, 80,000 and
13,000 depending on how skewed the word frequencies are. Job time went from 453 to 591 ms in the least
skewed case, was unchanged in the middle one, and fell from 412 to 336 ms in the most skewed.

The reason is specific to this setup and worth stating plainly: the shuffle here is a local file read,
which costs almost nothing, while the combiner is an extra process per map task per partition. The
combiner pays for itself when the shuffle crosses a network, and this experiment has no network.

### 5. A range partitioner is only as good as its split points

![Partitioner](results/figures/partitioner.png)

Sorting 80,000 records into 8 output files that are globally ordered needs a range partitioner. Split
the alphabet evenly and skewed keys put 59% of all records into one reduce task, whose run time was 25
ms against 7 ms for the slowest task otherwise. Split points taken from a sample of 2,000 keys bring
the largest task to 14%, close to the ideal 12.5%. Hash partitioning is as even (13%) but its output
files are not in order relative to one another.

The sample does not need to be large: 1,000 keys gave a largest share of 14% in the median and 15% in
the worst of 20 samples; 20 keys gave 26% and 36%.

### 6. For small tasks, the language's start-up time is most of the cost

![Languages](results/figures/languages.png)

All five word counts write the same bytes. On four large splits Rust and C++ process 19 and 18 MB/s,
Python 8.3, TypeScript 7.9 and Java 6.6. Cut the same input into 32 splits and Java falls to 1.9 MB/s
and TypeScript to 2.5, while Rust keeps 13.7.

| | Rust | C++ | Python | Java | TypeScript (Node) |
|---|---|---|---|---|---|
| start-up, map command on empty input | 1.1 ms | 1.5 ms | 17 ms | 31 ms | 49 ms |

A job with 32 map tasks, 4 partitions and a combiner starts 164 processes. At 49 ms each that is 8
seconds of processor time before a single word is counted.

### 7. PageRank works, and is about 550 times slower than NumPy at this size

![PageRank convergence](results/figures/pagerank.png)

A graph of 20,000 pages and 180,529 links, 1,046 of them dangling pages, 20 steps of the power
iteration as 21 chained jobs. The largest difference from the NumPy result was 1.7e-16.

| Implementation | Time for 20 steps |
|---|---|
| MapReduce, map and reduce in Python | 15.6 s |
| MapReduce, map and reduce in Rust | 11.1 s |
| NumPy, one process | 0.020 s |

Every step sends 221,575 records through the shuffle to move 180,529 numbers, because the link lists
travel along. This is not a defect of the implementation. MapReduce is for data that does not fit on
one machine, and a graph that fits in memory is the wrong test of it; the measurement is here so that
nobody reads the PageRank demo as a performance claim.

### 8. Workers beyond the number of cores add nothing

![Workers](results/figures/scaling.png)

One worker 4.03 s, two 2.05 s, and then 2.09, 1.96 and 2.06 s for three, four and six. Two cores do
two things at once.

## What did not work

- **The combiner as a speed-up.** Expected to be a clear win; on one machine it is not (finding 4).
- **The first PageRank design** needed two jobs per step to handle dangling pages. Postponing the
  correction to the next map step made it one (`docs/pagerank.md`).
- **Retrying forever.** The first coordinator put a failed task back in the queue unconditionally, so a
  bug in a map command hung the job. A task now fails the job after four failures of its command,
  while failures caused by a lost worker are not counted.
- **Kill tests that hit nothing.** The sort job finished in under 0.1 s, before the first scheduled
  `kill -9`, so the first version of experiment 1 reported twelve "survived" runs in which nobody had
  died. Tasks are now padded to 60 ms in that mode and every row of the table has real deaths.
- **Tests that kill a worker at a fixed time.** They passed or failed depending on how fast the machine
  was that second. The harness now kills a worker when a chosen event appears in the log (its first
  accepted map task), and the tests passed 11 times in a row.
- **Sorting by key alone.** It made the inverted index's output depend on which map task finished
  first. Values are sorted too.

## Limitations

- **One machine.** No real network, no real disks failing, no partitions between coordinator and
  workers. A worker that is alive but unreachable is treated like a dead one, and that path was
  exercised only through the unit tests with a fake clock.
- **The coordinator is a single point of failure**, as in the paper.
- **No distributed file system and no data locality.**
- **Process start per task** makes small tasks expensive (finding 6).
- **Map output is held in memory** before it is written; only the reduce side streams.
- **Timings are from a shared two-core machine.** Medians of three to five runs; differences of a few
  percent mean nothing.
- **Small data.** The largest input is 15 MB. Nothing here says how the design behaves at the sizes
  MapReduce was built for.
- **Determinism is required of applications** and not enforced: a map command that uses the clock or
  random numbers would break the byte-for-byte guarantee without the framework noticing.

## What was not run

- GitHub Actions (`.github/workflows/ci.yml`).
- Anything on macOS, Windows or ARM. The Go, Rust, C++, Java and TypeScript code is portable in
  principle; only Linux x86-64 was tried.
- More than one machine.

## Reproducing the results

```bash
make build
make results        # about 15 minutes: all four experiment scripts, then the figures
```

Or one at a time, from `experiments/`: `exp_faults.py` (finding 1), `exp_recovery.py` (2, 3),
`exp_shuffle.py` (4, 5), `exp_apps.py` (6, 7, 8), `make_figures.py`. Each writes a JSON file in
`results/`. Outputs and correctness counts repeat exactly; timings will differ on another machine, and
which worker dies when depends on scheduling, so attempt counts vary from run to run.

## Repository layout

```
framework/mr/          coordinator, worker, records and merge, job description (Go) and their tests
framework/cmd/         mrcoord and mrworker
apps/python/           word count, inverted index, grep, PageRank
apps/cpp|rust|java|typescript/   word count again; PageRank again in Rust
pymr/reference.py      the job in one process: the definition of a correct output
pymr/cluster.py        start a coordinator and workers, inject faults
pymr/jobs.py           job descriptions, split-point sampling
pymr/pagerank.py       the chain of jobs, and NumPy
pymr/data.py           synthetic text, documents, sort records, web graphs
pymr/analysis.py       DuckDB over the event log
sql/events.sql         the queries
experiments/           one script per group of findings, and the figures
results/               JSON and PNG, as produced by the runs reported above
docs/                  design, protocol, PageRank
```

## Testing

| Suite | Tests | What it covers |
|---|---|---|
| `go test ./...` in `framework/` | 15 | scheduling with a hand-moved clock: phases, lost workers, heartbeats, local disk, backup tasks, repeated failure, timeouts; partitioning vectors; merge |
| `tests/test_reference.py` | 15 | the reference against independent computations; split points; data generators; PageRank against NumPy and a dense solve |
| `tests/test_cluster.py` | 20 | every application on a real cluster equals the reference, with crashes, kills, slow workers; five languages agree; event-log queries |

## References

- J. Dean and S. Ghemawat. MapReduce: Simplified Data Processing on Large Clusters. OSDI 2004.
- L. Page, S. Brin, R. Motwani and T. Winograd. The PageRank Citation Ranking: Bringing Order to the Web. 1999.
- M. Zaharia et al. Improving MapReduce Performance in Heterogeneous Environments. OSDI 2008.
- MIT 6.5840 (formerly 6.824) Distributed Systems, Lab 1, whose shape this follows. No code from it is used.
