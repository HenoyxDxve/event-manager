# simulator/simulate.py
"""
Simulateur — Order Service & Payment Service
=============================================
Émet des événements réalistes vers l'Event Manager pour tester le système.

Utilisation :
    python simulator/simulate.py                  # 10 événements puis quitte
    python simulator/simulate.py --loop           # boucle infinie
    python simulator/simulate.py --count 5 --loop # 5 événements par cycle
"""
import argparse
import asyncio
import logging
import os
import random
import uuid

import httpx

# ── Configuration ─────────────────────────────────────────────────────────────
EVENT_MANAGER_URL = os.getenv("EVENT_MANAGER_URL", "http://localhost:8000")
INTERVAL          = float(os.getenv("SIMULATOR_INTERVAL", "1.5"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("simulator")


# ── Fabrique d'événements ─────────────────────────────────────────────────────
def make_order_created() -> dict:
    return {
        "event_type": "order.created",
        "source_service": "order",
        "payload": {
            "order_id":    str(uuid.uuid4())[:8].upper(),
            "customer_id": f"CUST-{random.randint(1000, 9999)}",
            "amount":      round(random.uniform(5.0, 500.0), 2),
            "currency":    "XOF",
            "items":       random.randint(1, 5),
        },
    }


def make_order_cancelled() -> dict:
    return {
        "event_type": "order.cancelled",
        "source_service": "order",
        "payload": {
            "order_id": str(uuid.uuid4())[:8].upper(),
            "reason":   random.choice([
                "customer_request", "payment_timeout", "out_of_stock"
            ]),
        },
    }


def make_payment_validated() -> dict:
    return {
        "event_type": "payment.validated",
        "source_service": "payment",
        "payload": {
            "payment_id": str(uuid.uuid4()),
            "order_id":   str(uuid.uuid4())[:8].upper(),
            "amount":     round(random.uniform(5.0, 500.0), 2),
            "method":     random.choice(["mobile_money", "card", "bank_transfer"]),
        },
    }


def make_payment_failed() -> dict:
    return {
        "event_type": "payment.failed",
        "source_service": "payment",
        "payload": {
            "payment_id": str(uuid.uuid4()),
            "order_id":   str(uuid.uuid4())[:8].upper(),
            "error":      random.choice([
                "insufficient_funds", "card_declined", "timeout"
            ]),
        },
    }


# Pondération : plus d'order.created que de payment.failed
EVENT_FACTORIES = [
    make_order_created,
    make_order_created,
    make_order_cancelled,
    make_payment_validated,
    make_payment_validated,
    make_payment_failed,
]


# ── Envoi d'un événement ──────────────────────────────────────────────────────
async def send_event(client: httpx.AsyncClient, event: dict) -> None:
    try:
        resp = await client.post(f"{EVENT_MANAGER_URL}/events", json=event)
        resp.raise_for_status()
        data = resp.json()
        logger.info(
            f"✅ Envoyé [{event['event_type']}] → id={data['id']} status={data['status']}"
        )
    except httpx.ConnectError:
        logger.error(
            f"❌ Impossible de joindre {EVENT_MANAGER_URL}. "
            f"L'Event Manager est-il démarré ?"
        )
    except Exception as exc:
        logger.error(f"❌ Erreur : {exc}")


# ── Boucle principale ─────────────────────────────────────────────────────────
async def run(count: int, loop: bool) -> None:
    logger.info(f"🚀 Simulateur démarré → cible : {EVENT_MANAGER_URL}")
    async with httpx.AsyncClient(timeout=10.0) as client:
        while True:
            for _ in range(count):
                factory = random.choice(EVENT_FACTORIES)
                event   = factory()
                await send_event(client, event)
                await asyncio.sleep(INTERVAL)
            if not loop:
                break
            logger.info("🔁 Cycle terminé. Prochain cycle dans 3s…")
            await asyncio.sleep(3)
    logger.info("✅ Simulateur terminé.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulateur Order & Payment Service")
    parser.add_argument("--count", type=int, default=10,
                        help="Nombre d'événements par cycle (défaut: 10)")
    parser.add_argument("--loop", action="store_true",
                        help="Mode continu (boucle infinie)")
    args = parser.parse_args()
    asyncio.run(run(args.count, args.loop))