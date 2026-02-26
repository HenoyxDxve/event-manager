# app/routers/internal.py
"""
Endpoint interne utilisé par le Notification Service
pour signaler qu'il a traité un événement (ACK).
"""
from fastapi import APIRouter, HTTPException, status
from app.services.event_service import get_event_by_id, mark_event_processed

router = APIRouter(prefix="/internal", tags=["Internal"])


@router.post(
    "/events/{event_id}/ack",
    summary="Acquittement d'un événement (Notification Service → Event Manager)",
)
def ack_event(event_id: str):
    event = get_event_by_id(event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Événement '{event_id}' introuvable",
        )
    if event.status == "PROCESSED":
        # Idempotent : déjà traité, pas d'erreur
        return {"id": event_id, "status": "already_processed"}

    mark_event_processed(event_id)
    return {"id": event_id, "status": "acknowledged"}