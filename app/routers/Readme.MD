# Event Manager

> Test technique — Stage Développeur Backend Python / FastAPI — Incubtek  
> Stack : Python 3.12 · FastAPI · SQLite · Docker

---

## Architecture

```
┌────────────────────────────────────────────────────────────────┐
│                        Docker Network                          │
│                                                                │
│  ┌──────────────┐  POST /events  ┌─────────────────────────┐  │
│  │ Order Service│───────────────►│                         │  │
│  │ (simulator)  │                │      Event Manager      │  │
│  └──────────────┘                │    FastAPI + SQLite      │  │
│                                  │                         │  │
│  ┌──────────────┐  POST /events  │  ┌───────────────────┐  │  │
│  │Payment Service───────────────►│  │   Table events    │  │  │
│  │ (simulator)  │                │  │   (SQLite)        │  │  │
│  └──────────────┘                │  └───────────────────┘  │  │
│                                  │                         │  │
│                                  │  ┌───────────────────┐  │  │
│                                  │  │  Worker asyncio   │  │  │
│                                  │  │  (PENDING→DONE)   │  │  │
│                                  │  └───────────────────┘  │  │
│                                  └──────────┬──────────────┘  │
│                                             │                  │
│                      GET /events?status=PENDING (polling 5s)  │
│                                             ▼                  │
│                       ┌─────────────────────────────────────┐  │
│                       │      Notification Service           │  │
│                       │   Lit les events → notifications.log│  │
│                       └─────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────┘
```

### Justification du choix d'architecture

**Ingestion : REST HTTP (POST /events)**
- Aucune infrastructure additionnelle (pas de broker Redis/Kafka)
- Cohérent avec la contrainte SQLite (pas de Redis)
- Persistance immédiate à la réception
- Idempotence via `event_id` optionnel

**Souscription : Pull HTTP (polling toutes les 5s)**
- Simple, suffisant pour valider le test (cf. consigne)
- Cohérent avec l'ingestion REST
- Facilement remplaçable par Webhook Push ou SSE en production

---

## Lancement

### Avec Docker (recommandé)

```bash
# 1. Copier la config
cp .env.example .env

# 2. Construire et démarrer
docker-compose up --build

# En arrière-plan
docker-compose up --build -d

# Voir les logs
docker-compose logs -f

# Arrêter
docker-compose down
```

### En local sans Docker (développement)

```bash
# Créer et activer l'environnement virtuel
python -m venv venv
source venv/bin/activate          # Mac/Linux
# venv\Scripts\activate           # Windows

# Installer les dépendances
pip install -r requirements.txt

# Démarrer l'Event Manager
uvicorn app.main:app --reload --port 8000

# Dans un autre terminal — Notification Service
pip install httpx
python notification_service/main.py

# Dans un autre terminal — Simulateur
python simulator/simulate.py --count 10
```

---

## Comment tester

### Documentation interactive (Swagger)

Ouvrez **http://localhost:8000/docs** dans votre navigateur.

### Health check

```bash
curl http://localhost:8000/health
```
Réponse :
```json
{"status": "ok", "version": "1.0.0", "uptime_seconds": 12.5}
```

### Envoyer des événements

```bash
# order.created
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "order.created",
    "source_service": "order",
    "payload": {"order_id": "ABC123", "amount": 49.99}
  }'

# payment.validated
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "payment.validated",
    "source_service": "payment",
    "payload": {"payment_id": "PAY-001", "order_id": "ABC123", "amount": 49.99}
  }'

# Idempotence : même event_id → retourne l'événement existant sans doublon
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "order.created",
    "source_service": "order",
    "event_id": "550e8400-e29b-41d4-a716-446655440000",
    "payload": {"order_id": "ABC123", "amount": 49.99}
  }'
```

### Consulter les événements

```bash
# Liste tous les événements (paginée)
curl "http://localhost:8000/events"

# Filtrer par statut
curl "http://localhost:8000/events?status=PENDING"
curl "http://localhost:8000/events?status=PROCESSED"

# Filtrer par type
curl "http://localhost:8000/events?event_type=order.created"

# Filtrer par service
curl "http://localhost:8000/events?source_service=payment"

# Combiné + pagination
curl "http://localhost:8000/events?status=PENDING&source_service=order&page=1&page_size=5"

# Détail d'un événement
curl "http://localhost:8000/events/{uuid}"
```

### Métriques

```bash
curl http://localhost:8000/metrics
```
Réponse :
```json
{
  "total_events": 25,
  "by_status": [
    {"status": "PROCESSED", "count": 20},
    {"status": "PENDING",   "count": 4},
    {"status": "FAILED",    "count": 1}
  ],
  "by_type": [
    {"event_type": "order.created",      "count": 10},
    {"event_type": "payment.validated",  "count": 8},
    {"event_type": "order.cancelled",    "count": 4},
    {"event_type": "payment.failed",     "count": 3}
  ]
}
```

### Lancer le simulateur manuellement

```bash
# 10 événements puis quitte
python simulator/simulate.py --count 10

# Mode boucle continue
python simulator/simulate.py --count 5 --loop
```

---

## Notification Service — Fonctionnement détaillé

```
Toutes les 5 secondes :
  GET /events?status=PENDING&page_size=50
       │
       ▼
  Pour chaque événement PENDING :
    1. Log console  →  "📬 TRAITEMENT event_id=... type=... payload=..."
    2. Écriture  →  notifications.log
    3. POST /internal/events/{id}/ack  →  status devient PROCESSED
```

**Consulter les logs** :
```bash
# Logs en temps réel
docker-compose logs -f notification-service

# Fichier notifications.log
docker exec notification-service cat /data/notifications.log
```

---

## Structure du projet

```
event-manager/
├── app/
│   ├── main.py                  # Application FastAPI + lifecycle
│   ├── db/
│   │   └── database.py          # Connexion SQLite, init table + indexes
│   ├── schemas/
│   │   └── event.py             # Modèles Pydantic (validation I/O)
│   ├── services/
│   │   ├── event_service.py     # CRUD + idempotence + métriques
│   │   └── worker.py            # Worker asyncio (BONUS)
│   └── routers/
│       ├── health.py            # GET /health
│       ├── ingest.py            # POST /events
│       ├── monitoring.py        # GET /events, /events/{id}, /metrics
│       └── internal.py          # POST /internal/events/{id}/ack
├── notification_service/
│   ├── main.py                  # Subscriber HTTP polling
│   └── requirements.txt
├── simulator/
│   └── simulate.py              # Mock Order & Payment Service
├── Dockerfile
├── Dockerfile.notification
├── Dockerfile.simulator
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

---

## Limites connues et améliorations possibles

| Limite | Amélioration |
|--------|-------------|
| SQLite non adapté à forte concurrence en écriture | Migrer vers PostgreSQL |
| Polling 5s = latence pour le Notification Service | Webhook Push ou Server-Sent Events |
| Worker et API dans le même process Python | Séparer en container dédié |
| Pas d'authentification sur les endpoints | API Key ou JWT / OAuth2 |
| Pas de dead letter queue | Table `failed_events` séparée pour analyse |
| Logs non structurés | Passer à JSON logging (structlog) |
| Pas de versioning des événements | Colonne `version TEXT DEFAULT '1.0'` |