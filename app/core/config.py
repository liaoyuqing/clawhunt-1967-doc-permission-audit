"""Runtime configuration. Secrets are only ever read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Application settings resolved from the environment at import time."""

    # When AUDIT_TEST_DSN is present the suite runs against a real PostgreSQL
    # server; otherwise it falls back to an in-memory SQLite database so that
    # offline regression still works.
    dsn: str | None
    schema_isolation: bool

    @property
    def backend(self) -> str:
        if not self.dsn:
            return "sqlite"
        return "postgresql" if self.dsn.startswith("postgres") else "sqlite"


def load_settings() -> Settings:
    raw = os.environ.get("AUDIT_TEST_DSN", "")
    dsn = raw.strip() or None
    return Settings(dsn=dsn, schema_isolation=bool(dsn))
