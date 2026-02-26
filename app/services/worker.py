# app/services/worker.py
"""
Worker asyncio — tourne en arrière-plan dans l'Event Manager.
Traite automatiquement les événements PENDING.
"""
import asyncio
import random
import logging
import os

from app.services.event_service import (
    get_pending_events,
    mark_event_processed,
    mark_event_failed,
)

logger = logging.getLogger("worker")

MAX_RETRIES       = int(os.getenv("MAX_RETRIES", "3"))
WORKER_INTERVAL   = int(os.getenv("WORKER_INTERVAL_SECONDS", "5"))


async def process_event(event) -> None:
    """
    Simule le traitement d'un événement.
    En production : envoi email, notification push, appel API externe…
    """
    logger.info(f"🔄 Traitement de {event.id} [{event.event_type}]")

    # Simule un appel I/O (ex: appel API externe)
    await asyncio.sleep(0.05)

    # Simule 5% d'échecs pour démontrer le mécanisme de retry
    if random.random() < 0.05:
        logger.warning(f"⚠️  Échec pour {event.id} — retry prévu")
        mark_event_failed(event.id, MAX_RETRIES)
    else:
        mark_event_processed(event.id)
        logger.info(f"✅ {event.id} → PROCESSED")


async def worker_loop() -> None:
    logger.info(f"🚀 Worker démarré (intervalle={WORKER_INTERVAL}s, max_retries={MAX_RETRIES})")
    while True:
        try:
            events = get_pending_events(limit=50)
            if events:
                logger.info(f"📦 {len(events)} événement(s) PENDING trouvé(s)")
                # Traitement parallèle de tous les events PENDING
                await asyncio.gather(*[process_event(e) for e in events])
        except Exception as exc:
            logger.error(f"Erreur worker : {exc}", exc_info=True)
        await asyncio.sleep(WORKER_INTERVAL)