# app/main.py
import asyncio
import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db.database import init_db
from app.routers import health, ingest, monitoring, internal
from app.services.worker import worker_loop

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

ENABLE_WORKER = os.getenv("ENABLE_WORKER", "true").lower() == "true"

# ── Application ───────────────────────────────────────────────────────────────
app = FastAPI(
    title="Event Manager",
    description="Service central de gestion d'événements pour une plateforme e-commerce.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Enregistrement des routers ────────────────────────────────────────────────
app.include_router(health.router)       # GET /health
app.include_router(ingest.router)       # POST /events
app.include_router(monitoring.router)   # GET /events, /events/{id}, /metrics
app.include_router(internal.router)     # POST /internal/events/{id}/ack


# ── Lifecycle (démarrage / arrêt) ─────────────────────────────────────────────
@app.on_event("startup")
async def on_startup():
    init_db()   # Crée la table et les indexes si inexistants
    if ENABLE_WORKER:
        asyncio.create_task(worker_loop())   # Lance le worker en arrière-plan
    else:
        logging.getLogger("main").info("Worker désactivé (ENABLE_WORKER=false)")


@app.on_event("shutdown")
async def on_shutdown():
    logging.getLogger("main").info("Event Manager arrêté.")