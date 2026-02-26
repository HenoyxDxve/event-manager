# app/services/event_service.py
import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from app.db.database import get_db
from app.schemas.event import EventIngest, EventResponse


def _row_to_response(row) -> EventResponse:
    """Convertit une ligne SQLite en objet EventResponse."""
    d = dict(row)
    d["payload"] = json.loads(d["payload"])   # désérialiser le JSON
    return EventResponse(**d)


# ── Créer un événement ────────────────────────────────────────────────────────
def create_event(data: EventIngest) -> EventResponse:
    event_id = data.event_id or str(uuid.uuid4())
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        # Idempotence : si l'event_id existe déjà, on retourne l'existant
        existing = conn.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()
        if existing:
            return _row_to_response(existing)

        conn.execute(
            """
            INSERT INTO events
                (id, event_type, source_service, payload, status, retry_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'PENDING', 0, ?, ?)
            """,
            (
                event_id,
                data.event_type,
                data.source_service,
                json.dumps(data.payload),   # sérialiser le payload en JSON
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()
    return _row_to_response(row)


# ── Lire un événement par son ID ──────────────────────────────────────────────
def get_event_by_id(event_id: str) -> Optional[EventResponse]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()
    if row is None:
        return None
    return _row_to_response(row)


# ── Lister les événements (avec filtres) ──────────────────────────────────────
def list_events(
    status: Optional[str] = None,
    event_type: Optional[str] = None,
    source_service: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[int, list[EventResponse]]:
    filters = []
    params: list = []

    if status:
        filters.append("status = ?")
        params.append(status)
    if event_type:
        filters.append("event_type = ?")
        params.append(event_type)
    if source_service:
        filters.append("source_service = ?")
        params.append(source_service)

    where = ("WHERE " + " AND ".join(filters)) if filters else ""

    with get_db() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM events {where}", params
        ).fetchone()[0]

        offset = (page - 1) * page_size
        rows = conn.execute(
            f"SELECT * FROM events {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            params + [page_size, offset],
        ).fetchall()

    return total, [_row_to_response(r) for r in rows]


# ── Métriques ─────────────────────────────────────────────────────────────────
def get_metrics() -> dict:
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        by_status = conn.execute(
            "SELECT status, COUNT(*) as count FROM events GROUP BY status"
        ).fetchall()
        by_type = conn.execute(
            "SELECT event_type, COUNT(*) as count FROM events GROUP BY event_type"
        ).fetchall()

    return {
        "total_events": total,
        "by_status": [{"status": r["status"], "count": r["count"]} for r in by_status],
        "by_type": [{"event_type": r["event_type"], "count": r["count"]} for r in by_type],
    }


# ── Fonctions utilisées par le worker ────────────────────────────────────────
def get_pending_events(limit: int = 50) -> list[EventResponse]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE status = 'PENDING' ORDER BY created_at ASC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_row_to_response(r) for r in rows]


def mark_event_processed(event_id: str) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        conn.execute(
            "UPDATE events SET status = 'PROCESSED', updated_at = ? WHERE id = ?",
            (now, event_id),
        )


def mark_event_failed(event_id: str, max_retries: int = 3) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        row = conn.execute(
            "SELECT retry_count FROM events WHERE id = ?", (event_id,)
        ).fetchone()
        if row is None:
            return
        new_count = row["retry_count"] + 1
        # Si on dépasse max_retries → FAILED, sinon reste PENDING pour un retry
        new_status = "FAILED" if new_count >= max_retries else "PENDING"
        conn.execute(
            "UPDATE events SET status = ?, retry_count = ?, updated_at = ? WHERE id = ?",
            (new_status, new_count, now, event_id),
        )