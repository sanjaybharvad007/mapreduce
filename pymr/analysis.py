"""The queries of sql/events.sql over a job's event log, with DuckDB."""
from __future__ import annotations

import re
from pathlib import Path

import duckdb
import pandas as pd

SQL = Path(__file__).resolve().parent.parent / "sql" / "events.sql"
COLUMNS = {"ms": "BIGINT", "event": "VARCHAR", "kind": "VARCHAR", "id": "BIGINT", "attempt": "BIGINT", "worker": "VARCHAR", "backup": "BOOLEAN", "detail": "VARCHAR"}


def queries() -> dict[str, str]:
    """The named queries of the SQL file."""
    parts = re.split(r"^-- name: (\w+)\n", SQL.read_text(), flags=re.M)
    return {name: text.strip() for name, text in zip(parts[1::2], parts[2::2])}


def load(events: list[dict] | str | Path) -> duckdb.DuckDBPyConnection:
    """A connection with the event log as the table `events`."""
    con = duckdb.connect()
    if isinstance(events, (str, Path)):
        columns = ", ".join(f"'{k}': '{v}'" for k, v in COLUMNS.items())
        con.execute(f"CREATE TABLE events AS SELECT * FROM read_json('{events}', format='newline_delimited', columns={{{columns}}})")
    else:
        frame = pd.DataFrame([{k: e.get(k) for k in COLUMNS} for e in events]).astype({"ms": "int64", "id": "Int64", "attempt": "Int64"})
        frame["backup"] = frame["backup"].fillna(False).astype(bool)
        con.register("frame", frame)
        con.execute("CREATE TABLE events AS SELECT * FROM frame")
    return con


def run(events, name: str) -> pd.DataFrame:
    return load(events).execute(queries()[name]).df()


def wasted_fraction(events) -> float:
    """The share of all attempt time that went into attempts whose result was not used."""
    outcomes = run(events, "outcomes")
    total = outcomes["millis"].sum()
    return float(outcomes.loc[outcomes["outcome"] != "done", "millis"].sum() / total) if total else 0.0
