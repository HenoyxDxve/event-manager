# app/routers/ingest.py
from fastapi import APIRouter, HTTPException, status
from app.schemas.event import EventIngest, EventResponse
from app.services.event_service import create_event

router = APIRouter(prefix="/events", tags=["Ingestion"])


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingérer un événement",
    description="Appelé par Order Service ou Payment Service. Idempotent si event_id fourni.",
)
def ingest_event(data: EventIngest) -> EventResponse:
    try:
        return create_event(data)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        )