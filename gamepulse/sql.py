"""SQLite metric views and saved checks for GamePulse."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .db import connect
from .paths import REPORTS_DIR, ROOT, ensure_dirs

SQL_DIR = ROOT / "sql"


def run_sql() -> dict:
    ensure_dirs()
    conn = connect()
    views = (SQL_DIR / "01_views.sql").read_text(encoding="utf-8")
    conn.executescript(views)
    text = (SQL_DIR / "02_queries.sql").read_text(encoding="utf-8")
    blocks = []
    name = None
    buf = []
    for line in text.splitlines():
        if line.strip().startswith("-- name:"):
            if name:
                blocks.append((name, "\n".join(buf).strip()))
            name = line.split(":", 1)[1].strip()
            buf = []
        else:
            buf.append(line)
    if name:
        blocks.append((name, "\n".join(buf).strip()))
    checks = {}
    for qname, sql in blocks:
        rows = [dict(r) for r in conn.execute(sql).fetchall()]
        if not rows:
            raise RuntimeError(f"SQL check returned no rows: {qname}")
        checks[qname] = {"rows": len(rows), "preview": rows[:3]}
    conn.close()
    (REPORTS_DIR / "sql_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"executed {len(blocks)} SQL queries; saved reports/sql_checks.json")
    return checks


if __name__ == "__main__":
    run_sql()
