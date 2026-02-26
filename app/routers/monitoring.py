# app/routers/monitoring.py
from fastapi import APIRouter, HTTPException, Query, status
from typing import Optional, Literal

from app.schemas.event import EventResponse, PaginatedEvents, MetricsResponse
from app.services.event_service import get_event_by_id, list_events, get_metrics

router = APIRouter(tags=["Monitoring"])


# ── GET /events ──────────────────────────────────────────────────────────────
@router.get(
    "/events",
    response_model=PaginatedEvents,
    summary="Liste paginée des événements (lecture seule)",
)
def list_events_route(
    status: Optional[Literal["PENDING", "PROCESSED", "FAILED"]] = Query(
        default=None, description="Filtrer par statut"
    ),
    event_type: Optional[str] = Query(
        default=None, description="Filtrer par type d'événement"
    ),
    source_service: Optional[str] = Query(
        default=None, description="Filtrer par service émetteur"
    ),
    page: int = Query(default=1, ge=1, description="Numéro de page"),
    page_size: int = Query(default=20, ge=1, le=100, description="Éléments par page"),
):
    total, items = list_events(
        status=status,
        event_type=event_type,
        source_service=source_service,
        page=page,
        page_size=page_size,
    )
    return PaginatedEvents(total=total, page=page, page_size=page_size, items=items)


# ── GET /events/{id} ─────────────────────────────────────────────────────────
@router.get(
    "/events/{event_id}",
    response_model=EventResponse,
    summary="Détail d'un événement par UUID",
)
def get_event_route(event_id: str):
    event = get_event_by_id(event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Événement '{event_id}' introuvable",
        )
    return event


# ── GET /metrics ─────────────────────────────────────────────────────────────
@router.get(
    "/metrics",
    response_model=MetricsResponse,
    summary="Statistiques globales",
)
def metrics_route():
    return get_metrics()