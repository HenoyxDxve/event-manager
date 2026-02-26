# app/routers/health.py
import time
from fastapi import APIRouter
from app.schemas.event import HealthResponse

router = APIRouter(tags=["Health"])

VERSION    = "1.0.0"
START_TIME = time.time()


@router.get("/health", response_model=HealthResponse, summary="État du service")
def health():
    return HealthResponse(
        status="ok",
        version=VERSION,
        uptime_seconds=round(time.time() - START_TIME, 2),
    )