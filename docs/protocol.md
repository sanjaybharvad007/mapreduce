# Protocol

Workers talk to the coordinator over HTTP with JSON bodies. All three calls are made by the worker;
the coordinator never calls a worker, so a worker behind any kind of network only needs to reach out.

## POST /task

Request: `{"worker": "w0-1"}`.

Response, one of:

```json
{"kind": "map", "id": 3, "attempt": 0, "input": "/data/split-0003.txt", "job": { ... }}
{"kind": "reduce", "id": 1, "attempt": 0, "map_dirs": ["/work/w0-1/map-0-0", "/work/w1-2/map-1-0"], "job": { ... }}
{"kind": "wait"}
{"kind": "exit"}
```

`map_dirs` has one entry per map task, in task order; the reduce task reads `part-<id>` in each.
`"backup": true` marks a second copy of a task that is already running elsewhere.

## POST /done

```json
{"worker": "w0-1", "kind": "map", "id": 3, "attempt": 0, "ok": true, "dir": "/work/w0-1/map-3-0",
 "stats": {"records_in": 750, "map_emitted": 9000, "records_out": 1310, "bytes_out": 13542, "app_millis": 21, "total_millis": 24}}
```

With `"ok": false` and an `"error"` string when the attempt failed. The coordinator answers `{}` in
every case, including when it ignores the report (unknown attempt, or a worker it has given up on).

## POST /ping

`{"worker": "w0-1"}` every 100 ms. A worker silent for `worker_timeout_ms` is declared lost.

## GET /status

The job summary so far, in the same form `mrcoord` prints when the job ends.

## The job file

| Field | Meaning | Default |
|---|---|---|
| `name` | a label | |
| `inputs` | input files; one map task each | required |
| `map`, `reduce` | commands as argument lists | required |
| `combine` | optional combiner command | none |
| `reducers` | number of reduce tasks and output files | required |
| `partitioner` | `hash` or `range` | `hash` |
| `split_points` | for `range`: `reducers - 1` ascending keys | |
| `work_dir`, `out_dir` | intermediate and output directories | required |
| `worker_timeout_ms` | silence after which a worker is lost | 2000 |
| `task_timeout_ms` | time after which an attempt is abandoned | 60000 |
| `backup`, `backup_after_factor` | backup tasks, and how late is late | off, 2 |
| `local_disk` | a lost worker's finished map output is lost too | off |
| `max_failures` | command failures of one task that fail the job | 4 |
| `env` | extra environment variables for the commands | none |

Commands also receive `MR_TASK_KIND`, `MR_TASK_ID` and `MR_REDUCERS`.

## The event log

`mrcoord -events file` writes one JSON object per line: `worker-joined`, `assign`, `done`, `late`,
`failed`, `abandoned`, `output-lost`, `worker-lost`, `job-done`, `job-failed`, each with the time in
milliseconds since the job started. `sql/events.sql` holds the queries that turn a log into per-attempt
and per-worker tables.
