from __future__ import annotations

import os
import sqlite3
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "fitment_kb.sqlite3"
SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"


def database_path() -> Path:
    configured = os.environ.get("FITMENT_DB_PATH")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_DB_PATH


def connect(path: Path | None = None) -> sqlite3.Connection:
    db_path = path or database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: Path | None = None) -> Path:
    db_path = path or database_path()
    with connect(db_path) as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        _apply_lightweight_migrations(conn)
    return db_path


def _apply_lightweight_migrations(conn: sqlite3.Connection) -> None:
    _add_column_if_missing(
        conn,
        "fitment_cases",
        "review_status",
        "TEXT NOT NULL DEFAULT 'pending' CHECK (review_status IN ('pending', 'approved', 'corrected', 'rejected', 'needs_more_info'))",
    )
    _add_column_if_missing(conn, "fitment_cases", "reviewed_by", "TEXT")
    _add_column_if_missing(conn, "fitment_cases", "reviewed_at", "TEXT")
    _add_column_if_missing(conn, "fitment_cases", "crm_external_id", "TEXT")
    _add_column_if_missing(conn, "fitment_rules", "source_case_id", "INTEGER REFERENCES fitment_cases(id) ON DELETE SET NULL")


def _add_column_if_missing(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
