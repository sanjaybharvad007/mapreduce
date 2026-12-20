-- Queries over a coordinator's event log (one JSON object per line), run by pymr/analysis.py with DuckDB.
-- `events` is the log as a table; an attempt is identified by (kind, id, attempt).

-- name: attempts
-- One row per attempt: who ran it, how long it took and how it ended.
WITH starts AS (
    SELECT kind, id, attempt, worker, backup, ms AS started FROM events WHERE event = 'assign'
), ends AS (
    SELECT kind, id, attempt, event AS outcome, ms AS ended FROM events WHERE event IN ('done', 'late', 'failed', 'abandoned')
)
SELECT s.kind, s.id, s.attempt, s.worker, coalesce(s.backup, false) AS backup, s.started,
       e.ended, coalesce(e.outcome, 'never reported') AS outcome, e.ended - s.started AS millis
FROM starts s LEFT JOIN ends e USING (kind, id, attempt)
ORDER BY s.started, s.kind, s.id, s.attempt;

-- name: outcomes
-- How the attempts of each kind ended, and the time that went into each outcome.
WITH starts AS (
    SELECT kind, id, attempt, ms AS started FROM events WHERE event = 'assign'
), ends AS (
    SELECT kind, id, attempt, event AS outcome, ms AS ended FROM events WHERE event IN ('done', 'late', 'failed', 'abandoned')
)
SELECT s.kind, coalesce(e.outcome, 'never reported') AS outcome, count(*) AS attempts,
       coalesce(sum(e.ended - s.started), 0) AS millis
FROM starts s LEFT JOIN ends e USING (kind, id, attempt)
GROUP BY ALL ORDER BY s.kind, outcome;

-- name: workers
-- What each worker did.
SELECT worker,
       count(*) FILTER (WHERE event = 'assign') AS assigned,
       count(*) FILTER (WHERE event = 'done') AS accepted,
       count(*) FILTER (WHERE event = 'late') AS late,
       count(*) FILTER (WHERE event = 'failed') AS failed,
       count(*) FILTER (WHERE event = 'abandoned') AS abandoned,
       bool_or(event = 'worker-lost') AS lost
FROM events WHERE worker IS NOT NULL AND worker <> ''
GROUP BY worker ORDER BY worker;

-- name: phases
-- When the map phase and the reduce phase began and ended (first assignment to last acceptance).
SELECT kind, min(ms) FILTER (WHERE event = 'assign') AS first_assigned, max(ms) FILTER (WHERE event = 'done') AS last_done
FROM events WHERE kind IN ('map', 'reduce') GROUP BY kind ORDER BY kind;

-- name: reexecuted
-- Tasks that were accepted more than once: map tasks whose output was lost with a worker.
SELECT kind, id, count(*) AS times_accepted FROM events WHERE event = 'done' GROUP BY kind, id HAVING count(*) > 1 ORDER BY kind, id;
