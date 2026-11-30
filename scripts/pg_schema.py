"""Per-run PostgreSQL schema helper (used by scripts/run_suite.py).

Each evidence run creates ONE schema, points search_path at it, and drops it
with DROP SCHEMA ... CASCADE at the end -- the only legal cleanup for an
append-only audit table. The DSN is passed in from the environment and never
printed.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import sys
import uuid

import psycopg
from sqlalchemy.engine import make_url


def to_libpq(sqlalchemy_url: str) -> str:
    """Accept the same URL the application uses; hand psycopg a libpq DSN."""
    url = make_url(sqlalchemy_url)
    parts = ["host=" + str(url.host), "port=" + str(url.port or 5432), "user=" + str(url.username)]
    if url.password:
        parts.append("password='" + url.password.replace("'", "\\'") + "'")
    parts.append("dbname=" + str(url.database))
    return " ".join(parts)


def main(argv: list[str]) -> int:
    dsn = to_libpq(sys.argv[1])
    action = sys.argv[2]
    schema = sys.argv[3] if len(argv) > 3 else ""
    with psycopg.connect(dsn, connect_timeout=15) as conn:
        conn.autocommit = True
        if action == "create":
            name = "evidence_" + uuid.uuid4().hex[:12]
            conn.execute("CREATE SCHEMA " + name)
            print(name)
        elif action == "drop":
            conn.execute("DROP SCHEMA IF EXISTS " + schema + " CASCADE")
            print("dropped")
        elif action == "banner":
            version = conn.execute("select version()").fetchone()[0]
            print(version.split(" on ")[0])
        else:
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
