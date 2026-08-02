"""
SQLite database layer.
Table creation, CRUD operations for all entities.
"""

import sqlite3
import logging
import os
from contextlib import contextmanager
from typing import Optional

from config import DB_PATH

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# Initialization
# ──────────────────────────────────────────────

def init_db() -> None:
    """Creates the DB file and all tables if they don't exist yet."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    with get_conn() as conn:
        conn.executescript("""
            PRAGMA journal_mode=WAL;

            CREATE TABLE IF NOT EXISTS sources (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                name     TEXT    NOT NULL,
                username TEXT    NOT NULL UNIQUE,
                enabled  INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS posts_raw (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id   INTEGER NOT NULL REFERENCES sources(id),
                message_id  INTEGER NOT NULL,
                text        TEXT    NOT NULL,
                text_hash   TEXT    NOT NULL UNIQUE,
                has_media   INTEGER NOT NULL DEFAULT 0,
                source_url  TEXT,
                created_at  TEXT    NOT NULL,
                processed   INTEGER NOT NULL DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_posts_raw_processed
                ON posts_raw (processed);

            CREATE TABLE IF NOT EXISTS queue (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                post_raw_id INTEGER NOT NULL REFERENCES posts_raw(id),
                text        TEXT    NOT NULL,
                source_name TEXT    NOT NULL,
                source_url  TEXT,
                status      TEXT    NOT NULL DEFAULT 'pending',
                publish_at  TEXT,
                created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_queue_status
                ON queue (status);

            CREATE TABLE IF NOT EXISTS published (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                queue_id            INTEGER NOT NULL REFERENCES queue(id),
                text                TEXT    NOT NULL,
                telegram_message_id INTEGER,
                published_at        TEXT    NOT NULL DEFAULT (datetime('now'))
            );
        """)
        logger.info("Database initialized: %s", DB_PATH)


@contextmanager
def get_conn():
    """Connection context manager. Auto-commits on success, rolls back on error."""
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ──────────────────────────────────────────────
# Sources
# ──────────────────────────────────────────────

def get_all_sources() -> list[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM sources WHERE enabled = 1"
        ).fetchall()


def upsert_source(name: str, username: str) -> int:
    """Inserts a source or updates its name, returns the id."""
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO sources (name, username) VALUES (?, ?)
            ON CONFLICT(username) DO UPDATE SET name = excluded.name
            """,
            (name, username),
        )
        row = conn.execute(
            "SELECT id FROM sources WHERE username = ?", (username,)
        ).fetchone()
        return row["id"]


# ──────────────────────────────────────────────
# posts_raw
# ──────────────────────────────────────────────

def post_hash_exists(text_hash: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM posts_raw WHERE text_hash = ?", (text_hash,)
        ).fetchone()
        return row is not None


def insert_raw_post(
    source_id: int,
    message_id: int,
    text: str,
    text_hash: str,
    has_media: bool,
    source_url: Optional[str],
    created_at: str,
) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO posts_raw
                (source_id, message_id, text, text_hash, has_media, source_url, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (source_id, message_id, text, text_hash, int(has_media), source_url, created_at),
        )
        return cur.lastrowid


def mark_post_processed(post_id: int) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE posts_raw SET processed = 1 WHERE id = ?", (post_id,)
        )


def get_unprocessed_posts(limit: int = 50) -> list[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT p.*, s.name AS source_name, s.username AS source_username
            FROM posts_raw p
            JOIN sources s ON s.id = p.source_id
            WHERE p.processed = 0
            ORDER BY p.created_at ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()


# ──────────────────────────────────────────────
# Queue
# ──────────────────────────────────────────────

def add_to_queue(
    post_raw_id: int,
    text: str,
    source_name: str,
    source_url: Optional[str] = None,
    publish_at: Optional[str] = None,
) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO queue (post_raw_id, text, source_name, source_url, publish_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (post_raw_id, text, source_name, source_url, publish_at),
        )
        return cur.lastrowid


def get_queue_item(queue_id: int) -> Optional[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM queue WHERE id = ?", (queue_id,)
        ).fetchone()


def update_queue_status(queue_id: int, status: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE queue SET status = ? WHERE id = ?", (status, queue_id)
        )


def update_queue_text(queue_id: int, new_text: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE queue SET text = ? WHERE id = ?", (new_text, queue_id)
        )


def get_pending_for_publish() -> list[sqlite3.Row]:
    """Returns delayed posts whose publish timer has expired."""
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT * FROM queue
            WHERE status = 'delayed'
              AND publish_at <= datetime('now')
            """,
        ).fetchall()


# ──────────────────────────────────────────────
# Published
# ──────────────────────────────────────────────

def save_published(queue_id: int, text: str, telegram_message_id: Optional[int]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO published (queue_id, text, telegram_message_id)
            VALUES (?, ?, ?)
            """,
            (queue_id, text, telegram_message_id),
        )


def get_recent_published_texts(limit: int = 100) -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT text FROM published ORDER BY published_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [r["text"] for r in rows]
