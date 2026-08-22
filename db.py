from __future__ import annotations

import json
import os
import re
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
    connection.execute("PRAGMA foreign_keys = ON")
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
                source_type TEXT NOT NULL DEFAULT 'manual',
                content_hash TEXT,
                last_synced_at TEXT,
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
            CREATE TABLE IF NOT EXISTS source_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                embedding_json TEXT NOT NULL,
                embedding_model TEXT NOT NULL,
                source_fingerprint TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(source_id) REFERENCES sources(id) ON DELETE CASCADE,
                UNIQUE(source_id, chunk_index, embedding_model)
            );
            CREATE INDEX IF NOT EXISTS source_chunks_model_idx
                ON source_chunks(embedding_model, source_id);
            CREATE VIRTUAL TABLE IF NOT EXISTS sources_fts USING fts5(
                title,
                category,
                content,
                content='sources',
                content_rowid='id',
                tokenize='unicode61 remove_diacritics 2'
            );
            CREATE TRIGGER IF NOT EXISTS sources_fts_insert AFTER INSERT ON sources BEGIN
                INSERT INTO sources_fts(rowid, title, category, content)
                VALUES (new.id, new.title, new.category, new.content);
            END;
            CREATE TRIGGER IF NOT EXISTS sources_fts_delete AFTER DELETE ON sources BEGIN
                INSERT INTO sources_fts(sources_fts, rowid, title, category, content)
                VALUES ('delete', old.id, old.title, old.category, old.content);
            END;
            CREATE TRIGGER IF NOT EXISTS sources_fts_update AFTER UPDATE OF title, category, content ON sources BEGIN
                INSERT INTO sources_fts(sources_fts, rowid, title, category, content)
                VALUES ('delete', old.id, old.title, old.category, old.content);
                INSERT INTO sources_fts(rowid, title, category, content)
                VALUES (new.id, new.title, new.category, new.content);
            END;
            """
        )

        columns = {row["name"] for row in db.execute("PRAGMA table_info(sources)").fetchall()}
        if "source_type" not in columns:
            db.execute("ALTER TABLE sources ADD COLUMN source_type TEXT NOT NULL DEFAULT 'manual'")
        if "content_hash" not in columns:
            db.execute("ALTER TABLE sources ADD COLUMN content_hash TEXT")
        if "last_synced_at" not in columns:
            db.execute("ALTER TABLE sources ADD COLUMN last_synced_at TEXT")

        db.execute("INSERT INTO sources_fts(sources_fts) VALUES ('rebuild')")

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


def list_sources(active_only: bool = False, limit: int | None = None) -> list[dict]:
    query = "SELECT * FROM sources"
    if active_only:
        query += " WHERE is_active = 1"
    query += " ORDER BY updated_at DESC"
    parameters: tuple = ()
    if limit is not None:
        query += " LIMIT ?"
        parameters = (limit,)
    with connect() as db:
        return [dict(row) for row in db.execute(query, parameters).fetchall()]


def replace_source_chunks(
    source_id: int,
    chunks: list[str],
    embeddings: list[list[float]],
    embedding_model: str,
    source_fingerprint: str,
) -> int:
    """Atomically replace one source's persisted vector index."""
    if len(chunks) != len(embeddings):
        raise ValueError("Parça ve embedding sayıları eşleşmiyor.")
    now = utc_now()
    with connect() as db:
        db.execute(
            "DELETE FROM source_chunks WHERE source_id = ? AND embedding_model = ?",
            (source_id, embedding_model),
        )
        db.executemany(
            """INSERT INTO source_chunks
            (source_id, chunk_index, content, embedding_json, embedding_model,
             source_fingerprint, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    source_id,
                    index,
                    content,
                    json.dumps(embedding, separators=(",", ":")),
                    embedding_model,
                    source_fingerprint,
                    now,
                )
                for index, (content, embedding) in enumerate(zip(chunks, embeddings))
            ],
        )
    return len(chunks)


def indexed_source_fingerprint(source_id: int, embedding_model: str) -> str | None:
    with connect() as db:
        row = db.execute(
            """SELECT source_fingerprint FROM source_chunks
            WHERE source_id = ? AND embedding_model = ?
            ORDER BY chunk_index LIMIT 1""",
            (source_id, embedding_model),
        ).fetchone()
        return row["source_fingerprint"] if row else None


def list_indexed_chunks(
    embedding_model: str,
    source_ids: list[int] | None = None,
    limit: int = 12_000,
) -> list[dict]:
    clauses = ["sc.embedding_model = ?", "s.is_active = 1"]
    parameters: list[str | int] = [embedding_model]
    if source_ids:
        placeholders = ",".join("?" for _ in source_ids)
        clauses.append(f"sc.source_id IN ({placeholders})")
        parameters.extend(source_ids)
    parameters.append(max(1, min(limit, 50_000)))
    with connect() as db:
        rows = db.execute(
            f"""SELECT sc.*, s.title, s.category, s.source_url, s.effective_date,
                       s.updated_at, s.source_type
            FROM source_chunks sc
            JOIN sources s ON s.id = sc.source_id
            WHERE {' AND '.join(clauses)}
            ORDER BY sc.source_id, sc.chunk_index
            LIMIT ?""",
            tuple(parameters),
        ).fetchall()
    results = []
    for row in rows:
        item = dict(row)
        item["embedding"] = json.loads(item.pop("embedding_json"))
        results.append(item)
    return results


def embedding_stats(embedding_model: str | None = None) -> dict:
    where = "WHERE embedding_model = ?" if embedding_model else ""
    parameters = (embedding_model,) if embedding_model else ()
    with connect() as db:
        row = db.execute(
            f"""SELECT COUNT(*) AS chunks, COUNT(DISTINCT source_id) AS sources,
                       MAX(created_at) AS last_indexed_at
                FROM source_chunks {where}""",
            parameters,
        ).fetchone()
        return dict(row)


SEARCH_STOPWORDS = {
    "acaba", "ama", "bana", "ben", "bir", "bu", "da", "de", "diye", "en",
    "gibi", "hakkında", "hangi", "için", "ile", "mı", "mi", "mu", "mü",
    "nasıl", "ne", "neden", "nerede", "olan", "olarak", "olur", "ve", "veya",
    "yapabilirim", "nedir", "istiyorum",
}


INTENT_SEARCH_MARKERS = {
    "academic_calendar": ("Akademik Takvim",),
    "erasmus": ("Erasmus", "Değişim"),
    "yandal": ("Yandal",),
    "cap": ("ÇAP", "Çift Anadal"),
    "documents": ("Belge", "Transkript"),
    "finance": ("Ücret", "Burs", "Harç", "Katkı Payı"),
    "transfer": ("Yatay Geçiş",),
    "graduation": ("Mezuniyet", "Diploma"),
    "registration_admin": ("Kayıt İşlemleri", "Kayıt Dondurma", "Kayıt Sildirme"),
    "identity_card": ("Kimlik Kartı", "Belge İşlemleri"),
    "exemption": ("Muafiyet", "İntibak"),
    "course_conflict": ("Ders",),
    "makeup_exam": ("Mazeret Sınav",),
    "grade_appeal": ("Not İtiraz", "Maddi Hata"),
}


def search_sources(question: str, limit: int = 120, intent: str | None = None) -> list[dict]:
    normalized = question.translate(str.maketrans({"I": "ı", "İ": "i"})).lower()
    terms = [
        term for term in re.findall(r"[a-zçğıöşü0-9]+", normalized)
        if len(term) > 1 and term not in SEARCH_STOPWORDS
    ]
    unique_terms = list(dict.fromkeys(terms))[:16]
    if not unique_terms:
        return []
    expression = " OR ".join(f'"{term}"*' for term in unique_terms)
    try:
        with connect() as db:
            rows = db.execute(
                """SELECT sources.*, bm25(sources_fts, 7.0, 3.0, 1.0) AS search_rank
                FROM sources_fts
                JOIN sources ON sources.id = sources_fts.rowid
                WHERE sources_fts MATCH ? AND sources.is_active = 1
                ORDER BY search_rank
                LIMIT ?""",
                (expression, max(1, min(limit, 300))),
            ).fetchall()
            results = [dict(row) for row in rows]
            markers = INTENT_SEARCH_MARKERS.get(intent or "", ())
            if markers:
                clauses = []
                parameters: list[str | int] = []
                for marker in markers:
                    clauses.append("(title LIKE ? OR category LIKE ?)")
                    parameters.extend((f"%{marker}%", f"%{marker}%"))
                parameters.append(12)
                supplemental = db.execute(
                    f"""SELECT * FROM sources
                    WHERE is_active = 1 AND ({' OR '.join(clauses)})
                    ORDER BY updated_at DESC LIMIT ?""",
                    tuple(parameters),
                ).fetchall()
                seen_ids = {source["id"] for source in results}
                results.extend(dict(row) for row in supplemental if row["id"] not in seen_ids)
            return results
    except sqlite3.OperationalError:
        return list_sources(active_only=True, limit=limit)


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


def upsert_web_source(title: str, category: str, content: str, source_url: str,
                      effective_date: str | None, content_hash: str) -> tuple[dict, str]:
    """Create or refresh an official web source without duplicating its canonical URL."""
    now = utc_now()
    with connect() as db:
        existing = db.execute(
            "SELECT * FROM sources WHERE source_url = ? ORDER BY id LIMIT 1",
            (source_url,),
        ).fetchone()
        if existing:
            status = "unchanged" if existing["content_hash"] == content_hash else "updated"
            if status == "updated":
                db.execute(
                    """UPDATE sources
                    SET title = ?, category = ?, content = ?, effective_date = ?,
                        source_type = 'official_web', content_hash = ?,
                        last_synced_at = ?, updated_at = ?
                    WHERE id = ?""",
                    (
                        title, category, content, effective_date, content_hash,
                        now, now, existing["id"],
                    ),
                )
                db.execute("DELETE FROM source_chunks WHERE source_id = ?", (existing["id"],))
            else:
                db.execute(
                    """UPDATE sources
                    SET title = ?, category = ?, effective_date = ?,
                        source_type = 'official_web', last_synced_at = ?
                    WHERE id = ?""",
                    (title, category, effective_date, now, existing["id"]),
                )
            row = db.execute("SELECT * FROM sources WHERE id = ?", (existing["id"],)).fetchone()
            return dict(row), status

        cursor = db.execute(
            """INSERT INTO sources
            (title, category, content, source_url, effective_date, is_active,
             source_type, content_hash, last_synced_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, 'official_web', ?, ?, ?, ?)""",
            (title, category, content, source_url, effective_date, content_hash, now, now, now),
        )
        row = db.execute("SELECT * FROM sources WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return dict(row), "added"


def deactivate_web_source(source_url: str) -> None:
    with connect() as db:
        db.execute(
            """UPDATE sources
            SET is_active = 0, updated_at = ?
            WHERE source_url = ? AND source_type = 'official_web'""",
            (utc_now(), source_url),
        )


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
        official_count = db.execute(
            "SELECT COUNT(*) c FROM sources WHERE source_type = 'official_web'"
        ).fetchone()["c"]
        last_sync = db.execute(
            "SELECT MAX(last_synced_at) value FROM sources WHERE source_type = 'official_web'"
        ).fetchone()["value"]
        question_count = db.execute("SELECT COUNT(*) c FROM questions").fetchone()["c"]
        embedding_row = db.execute(
            """SELECT COUNT(*) chunks, COUNT(DISTINCT source_id) sources,
                      MAX(created_at) last_indexed_at FROM source_chunks"""
        ).fetchone()
        return {
            "sources": source_count,
            "active_sources": active_count,
            "official_sources": official_count,
            "last_official_sync": last_sync,
            "questions": question_count,
            "indexed_sources": embedding_row["sources"],
            "indexed_chunks": embedding_row["chunks"],
            "last_indexed_at": embedding_row["last_indexed_at"],
        }
