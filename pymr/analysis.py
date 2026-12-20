"""The queries of sql/events.sql over a job's event log, with DuckDB."""
from __future__ import annotations

import re
from pathlib import Path

import duckdb
import pandas as pd

SQL = Path(__file__).resolve().parent.parent / "sql" / "events.sql"
COLUMNS = {"ms": "BIGINT", "event": "VARCHAR", "kind": "VARCHAR", "id": "BIGINT", "attempt": "BIGINT", "worker": "VARCHAR", "backup": "BOOLEAN", "detail": "VARCHAR"}
