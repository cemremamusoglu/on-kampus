from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("ON_KAMPUS_DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "on_kampus.db"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def init_db() -> None:
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                source_url TEXT,
                effective_date TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                source_ids TEXT NOT NULL,
                mode TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        count = db.execute("SELECT COUNT(*) AS count FROM sources").fetchone()["count"]
        if count == 0:
            seed_path = DATA_DIR / "sample_sources.json"
            if seed_path.exists():
                for item in json.loads(seed_path.read_text(encoding="utf-8")):
                    now = utc_now()
                    db.execute(
                        """INSERT INTO sources
                        (title, category, content, source_url, effective_date, is_active, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, 1, ?, ?)""",
                        (
                            item["title"], item["category"], item["content"],
                            item.get("source_url"), item.get("effective_date"), now, now,
                        ),
                    )


def list_sources(active_only: bool = False) -> list[dict]:
    query = "SELECT * FROM sources"
    if active_only:
        query += " WHERE is_active = 1"
    query += " ORDER BY updated_at DESC"
    with connect() as db:
        return [dict(row) for row in db.execute(query).fetchall()]


def add_source(title: str, category: str, content: str, source_url: str | None = None,
               effective_date: str | None = None) -> dict:
    now = utc_now()
    with connect() as db:
        cursor = db.execute(
            """INSERT INTO sources
            (title, category, content, source_url, effective_date, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, ?)""",
            (title, category, content, source_url, effective_date, now, now),
        )
        source_id = cursor.lastrowid
        return dict(db.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone())


def toggle_source(source_id: int) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT is_active FROM sources WHERE id = ?", (source_id,)).fetchone()
        if not row:
            return None
        db.execute(
            "UPDATE sources SET is_active = ?, updated_at = ? WHERE id = ?",
            (0 if row["is_active"] else 1, utc_now(), source_id),
        )
        return dict(db.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone())


def delete_source(source_id: int) -> bool:
    with connect() as db:
        return db.execute("DELETE FROM sources WHERE id = ?", (source_id,)).rowcount > 0


def log_question(question: str, answer: str, source_ids: list[int], mode: str) -> None:
    with connect() as db:
        db.execute(
            "INSERT INTO questions (question, answer, source_ids, mode, created_at) VALUES (?, ?, ?, ?, ?)",
            (question, answer, json.dumps(source_ids), mode, utc_now()),
        )


def stats() -> dict:
    with connect() as db:
        source_count = db.execute("SELECT COUNT(*) c FROM sources").fetchone()["c"]
        active_count = db.execute("SELECT COUNT(*) c FROM sources WHERE is_active = 1").fetchone()["c"]
        question_count = db.execute("SELECT COUNT(*) c FROM questions").fetchone()["c"]
        return {"sources": source_count, "active_sources": active_count, "questions": question_count}

