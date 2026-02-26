# app/db/database.py
import sqlite3
import os
from contextlib import contextmanager

DATABASE_URL = os.getenv("DATABASE_URL", "events.db")


def get_connection():
    conn = sqlite3.connect(DATABASE_URL, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def get_db():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id              TEXT PRIMARY KEY,
                event_type      TEXT NOT NULL,
                source_service  TEXT NOT NULL,
                payload         TEXT NOT NULL,
                status          TEXT NOT NULL DEFAULT 'PENDING'
                                CHECK(status IN ('PENDING','PROCESSED','FAILED')),
                retry_count     INTEGER NOT NULL DEFAULT 0,
                created_at      DATETIME NOT NULL DEFAULT (datetime('now')),
                updated_at      DATETIME NOT NULL DEFAULT (datetime('now'))
            )
        """)
        # Index pour les filtres fréquents (performance)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_status   ON events(status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_type     ON events(event_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_service  ON events(source_service)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_created  ON events(created_at)")
    print("✅ Base de données initialisée")