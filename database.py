"""SQLite storage for students, sessions and warnings (file: focus.db)."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "focus.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS students (
                student_id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name         TEXT UNIQUE NOT NULL,
                total_points INTEGER NOT NULL DEFAULT 0,
                is_blocked   INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS sessions (
                session_id     INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id     INTEGER NOT NULL REFERENCES students(student_id),
                start_time     TEXT NOT NULL,
                end_time       TEXT,
                status         TEXT NOT NULL,
                session_points INTEGER NOT NULL DEFAULT 0,
                duration_sec   INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS warnings (
                warning_id   INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id   INTEGER NOT NULL REFERENCES sessions(session_id),
                type         TEXT NOT NULL,
                triggered_at TEXT NOT NULL
            );
            """
        )
        # Migration for databases created before the admin panel existed.
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(students)")]
        if "is_blocked" not in cols:
            conn.execute(
                "ALTER TABLE students ADD COLUMN is_blocked INTEGER NOT NULL DEFAULT 0"
            )
