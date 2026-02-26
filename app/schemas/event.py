# app/schemas/event.py
from pydantic import BaseModel, Field
from typing import Any, Optional, Literal
from datetime import datetime


# ── Ce que les services envoient à l'Event Manager ──────────────────────────
class EventIngest(BaseModel):
    event_type: str = Field(..., examples=["order.created"])
    source_service: str = Field(..., examples=["order"])
    payload: dict[str, Any] = Field(..., examples=[{"order_id": "abc123", "amount": 49.99}])
    # Champ optionnel pour éviter les doublons (idempotence)
    event_id: Optional[str] = Field(
        default=None,
        description="UUID optionnel fourni par l'émetteur pour l'idempotence"
    )


# ── Ce que l'API renvoie au client ───────────────────────────────────────────
class EventResponse(BaseModel):
    id: str
    event_type: str
    source_service: str
    payload: Any
    status: str
    retry_count: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── Réponse de la liste paginée ──────────────────────────────────────────────
class PaginatedEvents(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[EventResponse]


# ── Métriques ────────────────────────────────────────────────────────────────
class StatusCount(BaseModel):
    status: str
    count: int


class TypeCount(BaseModel):
    event_type: str
    count: int


class MetricsResponse(BaseModel):
    total_events: int
    by_status: list[StatusCount]
    by_type: list[TypeCount]


# ── Health ───────────────────────────────────────────────────────────────────
class HealthResponse(BaseModel):
    status: str
    version: str
    uptime_seconds: float