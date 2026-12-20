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
