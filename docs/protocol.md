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
