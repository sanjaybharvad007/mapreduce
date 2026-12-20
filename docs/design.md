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

## Coordinator

One process, one job. State per task: idle, running or done, the attempts in flight, and for a finished
map task the directory holding its output and the worker that wrote it.

`NextTask` (a worker asks for work):

1. a worker that was given up on is told to exit, since its files have been deleted;
2. any idle task of the current phase is handed out; the reduce phase starts when every map task is done;
3. otherwise, if backup tasks are on, the longest-running task without a backup gets a second copy,
   provided it has run longer than `backup_after_factor` times the median duration of its finished
   siblings and the asking worker is not the one already running it;
4. otherwise the worker waits and asks again.

`Finish` (a worker reports): an unknown attempt or a dead worker is ignored. The first successful
attempt of a task is accepted; a later one is recorded as late and dropped. A failed attempt puts the
task back in the queue, and after `max_failures` failures of its command the job is given up, because a
deterministic command that failed four times on the same input will fail a fifth time. A reduce attempt
that failed because a map output file was missing is not counted: that is the worker loss, not a bug.

`Check` (every 50 ms): a worker that has not been heard from for `worker_timeout_ms` is declared lost.
Its running attempts are abandoned, and if `local_disk` is set its *finished* map tasks go back to idle
too, because their output lived on the machine that died (paper, section 3.3). Finished reduce tasks are
never re-executed: their output is in the shared output directory.

## Worker

A loop: ask for a task, do it, report. A second goroutine sends a heartbeat every 100 ms so that a long
task is not mistaken for a dead machine.

A map task runs the map command on its split, partitions the records, sorts each partition, optionally
pipes it through the combiner, and writes one file per partition into a temporary directory that is
renamed when complete. A reduce task opens the same partition file of every map task, merges them with a
heap holding one record per file, and streams the result into the reduce command; the output goes to a
temporary file renamed to `part-NNNNN`.

The renames are the commit points. A map attempt that dies leaves a `.tmp-` directory nobody refers to.
Two copies of a reduce task both rename identical bytes onto the same name.

## Fault injection

A worker can be told to die at each of six checkpoints in a task (`-crash p`), to sleep before a task
with some probability (`-stall`), or to be slow in every task (`-slow-ms`). Dying is `os.Exit(137)`: no
report, no cleanup. The harness in `pymr/cluster.py` can also send `kill -9` at chosen times, and it
replaces dead workers with new ones under new names, as a cluster manager would.

## What is not here

- **The coordinator is a single point of failure.** The paper's answer was to restart the job; so is this one's.
- **No distributed file system.** Inputs, intermediate files and outputs are local files, and "local disk"
  is simulated by deleting a lost worker's directory.
- **No data locality**, since there is one machine.
- **No bad-record skipping** (paper, section 4.6) and no counters beyond the per-task statistics.
- **A map task's output is held in memory** before it is written; only the reduce side streams.
