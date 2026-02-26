# notification_service/main.py
"""
Notification Service — Subscriber HTTP Pull (polling)
======================================================
Toutes les POLL_INTERVAL secondes :
  1. Appelle GET /events?status=PENDING sur l'Event Manager
  2. Pour chaque événement :
     a. Log dans la console (stdout)
     b. Écrit dans notifications.log  ← action observable requise
     c. Envoie un ACK à l'Event Manager (POST /internal/events/{id}/ack)
"""
import asyncio
import json
import logging
import os
import httpx

# ── Configuration ─────────────────────────────────────────────────────────────
EVENT_MANAGER_URL = os.getenv("EVENT_MANAGER_URL", "http://localhost:8000")
POLL_INTERVAL     = int(os.getenv("POLL_INTERVAL_SECONDS", "5"))
LOG_FILE          = os.getenv("NOTIFICATION_LOG", "notifications.log")
PAGE_SIZE         = int(os.getenv("PAGE_SIZE", "50"))

# ── Logging (console + fichier) ───────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("notification-service")

# Ajoute un handler fichier pour notifications.log
file_handler = logging.FileHandler(LOG_FILE)
file_handler.setFormatter(
    logging.Formatter("%(asctime)s [%(levelname)s]: %(message)s")
)
logger.addHandler(file_handler)


# ── Traitement d'un événement ─────────────────────────────────────────────────
def process_event(event: dict) -> None:
    """
    Simule l'envoi d'une notification (email, SMS, push…).
    En production, on appellerait ici un service d'envoi réel.
    """
    logger.info(
        f"📬 TRAITEMENT event_id={event['id']} "
        f"type={event['event_type']} "
        f"source={event['source_service']} "
        f"payload={json.dumps(event['payload'])}"
    )
    # L'écriture dans notifications.log est automatique via le file_handler ci-dessus.


# ── Acquittement auprès de l'Event Manager ────────────────────────────────────
async def ack_event(client: httpx.AsyncClient, event_id: str) -> None:
    try:
        resp = await client.post(
            f"{EVENT_MANAGER_URL}/internal/events/{event_id}/ack"
        )
        if resp.status_code == 200:
            logger.debug(f"✅ ACK envoyé pour {event_id}")
        else:
            logger.warning(f"⚠️  ACK échoué pour {event_id} : {resp.status_code}")
    except Exception as exc:
        logger.error(f"Erreur ACK pour {event_id} : {exc}")


# ── Un cycle de polling ───────────────────────────────────────────────────────
async def poll_once(client: httpx.AsyncClient) -> None:
    try:
        resp = await client.get(
            f"{EVENT_MANAGER_URL}/events",
            params={"status": "PENDING", "page_size": PAGE_SIZE},
        )
        resp.raise_for_status()
        data   = resp.json()
        events = data.get("items", [])

        if not events:
            logger.debug("Aucun événement PENDING.")
            return

        logger.info(f"🔍 {len(events)} événement(s) PENDING trouvé(s)")
        for event in events:
            process_event(event)
            await ack_event(client, event["id"])

    except httpx.ConnectError:
        logger.warning(
            f"Impossible de joindre l'Event Manager ({EVENT_MANAGER_URL}). Nouvelle tentative…"
        )
    except Exception as exc:
        logger.error(f"Erreur de polling : {exc}", exc_info=True)


# ── Boucle principale ─────────────────────────────────────────────────────────
async def main() -> None:
    logger.info(
        f"🚀 Notification Service démarré "
        f"(cible={EVENT_MANAGER_URL}, intervalle={POLL_INTERVAL}s, log={LOG_FILE})"
    )
    async with httpx.AsyncClient(timeout=10.0) as client:
        while True:
            await poll_once(client)
            await asyncio.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    asyncio.run(main())