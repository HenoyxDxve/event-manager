# Event Manager

> Test technique — Stage Développeur Backend Python / FastAPI — Incubtek  
> Stack : Python 3.12 · FastAPI · SQLite · Docker

---

## 1. Architecture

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
│  │PaymentService│───────────────►│  │   Table events    │  │  │
│  │ (simulator)  │                │  │     (SQLite)      │  │  │
│  └──────────────┘                │  └───────────────────┘  │  │
│                                  │                         │  │
│                                  │  ┌───────────────────┐  │  │
│                                  │  │  Worker asyncio   │  │  │
│                                  │  │  (PENDING → DONE) │  │  │
│                                  │  └───────────────────┘  │  │
│                                  └──────────┬──────────────┘  │
│                                             │                  │
│                     GET /events?status=PENDING (polling 5s)   │
│                                             ▼                  │
│                      ┌──────────────────────────────────────┐  │
│                      │      Notification Service            │  │
│                      │  Lit les events → notifications.log  │  │
│                      └──────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────┘
```

### Description des services

| Service | Rôle | Port |
|---------|------|------|
| **event-manager** | Reçoit, stocke et expose les événements. Héberge le worker asyncio (bonus). | 8000 |
| **notification-service** | Subscriber : poll les événements PENDING, les traite et écrit dans `notifications.log`. | — |
| **simulator** | Remplace les vrais Order Service et Payment Service. Émet des événements réalistes. | — |

### Justification des choix d'architecture

**Ingestion — REST HTTP (`POST /events`)**

Choix recommandé par la consigne pour démarrer. Aucune infrastructure additionnelle (pas de broker Redis/Kafka), cohérent avec la contrainte SQLite imposée, et persistance immédiate à la réception. L'idempotence est assurée par le champ `event_id` optionnel côté émetteur : si le même `event_id` est reçu deux fois, l'événement existant est retourné sans créer de doublon.

**Souscription — Pull HTTP (polling toutes les 5s)**

Cohérent avec l'ingestion REST et suffisant pour valider le test selon la consigne. Le Notification Service interroge régulièrement `GET /events?status=PENDING`, traite chaque événement, puis envoie un acquittement à l'Event Manager via `POST /internal/events/{id}/ack`. Facilement remplaçable par Webhook Push ou Server-Sent Events en production.

---

## 2. Lancement

### Prérequis

- [Docker](https://www.docker.com/products/docker-desktop) ≥ 20.10
- Docker Compose ≥ 2.0

### Avec Docker (recommandé)

```bash
# 1. Copier la configuration
cp .env.example .env

# 2. Construire et démarrer tous les services
docker-compose up --build

# En arrière-plan
docker-compose up --build -d

# Voir les logs en temps réel
docker-compose logs -f

# Arrêter proprement
docker-compose down
```

Les services démarrent automatiquement dans cet ordre grâce aux health checks :
1. `event-manager` — attend d'être healthy sur `/health`
2. `notification-service` — démarre une fois event-manager healthy
3. `simulator` — démarre une fois event-manager healthy

### En local sans Docker

Ouvrez **3 terminaux** :

**Terminal 1 — Event Manager :**
```bash
python -m venv venv
source venv/bin/activate        # Mac/Linux
# venv\Scripts\activate         # Windows

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — Notification Service :**
```bash
source venv/bin/activate
python notification_service/main.py
```

**Terminal 3 — Simulateur :**
```bash
source venv/bin/activate
python simulator/simulate.py --count 10
```

---

## 3. Comment tester

### Documentation interactive (Swagger UI)

Une fois démarré, ouvrez **http://localhost:8000/docs** pour tester tous les endpoints visuellement.

---

### Health check

```bash
curl http://localhost:8000/health
```

```json
{
  "status": "ok",
  "version": "1.0.0",
  "uptime_seconds": 12.5
}
```

---

### Envoyer des événements (ingestion)

```bash
# order.created
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "order.created",
    "source_service": "order",
    "payload": {"order_id": "ABC123", "amount": 49.99}
  }'

# order.cancelled
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "order.cancelled",
    "source_service": "order",
    "payload": {"order_id": "ABC123", "reason": "customer_request"}
  }'

# payment.validated
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "payment.validated",
    "source_service": "payment",
    "payload": {"payment_id": "PAY-001", "order_id": "ABC123", "amount": 49.99}
  }'

# payment.failed
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "payment.failed",
    "source_service": "payment",
    "payload": {"payment_id": "PAY-002", "order_id": "XYZ789", "error": "insufficient_funds"}
  }'

# Avec event_id pour l'idempotence (renvoyer le même event_id ne crée pas de doublon)
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "order.created",
    "source_service": "order",
    "event_id": "550e8400-e29b-41d4-a716-446655440000",
    "payload": {"order_id": "ABC123", "amount": 49.99}
  }'
```

---

### Consulter les événements (monitoring — lecture seule)

```bash
# Tous les événements (paginés)
curl "http://localhost:8000/events"

# Filtrer par statut
curl "http://localhost:8000/events?status=PENDING"
curl "http://localhost:8000/events?status=PROCESSED"
curl "http://localhost:8000/events?status=FAILED"

# Filtrer par type d'événement
curl "http://localhost:8000/events?event_type=order.created"

# Filtrer par service émetteur
curl "http://localhost:8000/events?source_service=payment"

# Filtres combinés + pagination
curl "http://localhost:8000/events?status=PENDING&source_service=order&page=1&page_size=5"

# Détail complet d'un événement par UUID
curl "http://localhost:8000/events/550e8400-e29b-41d4-a716-446655440000"
```

---

### Métriques

```bash
curl http://localhost:8000/metrics
```

```json
{
  "total_events": 25,
  "by_status": [
    {"status": "PROCESSED", "count": 20},
    {"status": "PENDING",   "count": 4},
    {"status": "FAILED",    "count": 1}
  ],
  "by_type": [
    {"event_type": "order.created",     "count": 10},
    {"event_type": "payment.validated", "count": 8},
    {"event_type": "order.cancelled",   "count": 4},
    {"event_type": "payment.failed",    "count": 3}
  ]
}
```

---

### Lancer le simulateur manuellement

```bash
# Envoyer 10 événements puis quitter
python simulator/simulate.py --count 10

# Mode boucle continue (utile pour tester le worker et le Notification Service)
python simulator/simulate.py --count 5 --loop
```

---

## 4. Comment le Notification Service récupère et traite les événements

Le Notification Service fonctionne en mode **Pull HTTP (polling)** — il interroge l'Event Manager toutes les 5 secondes sans aucun broker intermédiaire.

```
Toutes les 5 secondes :
  │
  ▼
  GET /events?status=PENDING&page_size=50
  │
  ▼
  Pour chaque événement PENDING reçu :
    1. Log console  →  "📬 TRAITEMENT event_id=... type=... payload=..."
    2. Écriture dans notifications.log  ← action observable
    3. POST /internal/events/{id}/ack  →  Event Manager marque l'event PROCESSED
```

### Consulter les logs

```bash
# Logs en temps réel
docker-compose logs -f notification-service

# Lire le fichier notifications.log
docker exec notification-service cat /data/notifications.log
```

### Exemple de ligne dans `notifications.log`

```
2025-01-15 10:30:05 [INFO]: 📬 TRAITEMENT event_id=abc-123 type=order.created source=order payload={"order_id": "XYZ", "amount": 49.99}
```

---

## Worker interne (bonus)

Un **worker asyncio** tourne en arrière-plan dans le process de l'Event Manager :

- S'exécute toutes les `WORKER_INTERVAL_SECONDS` secondes (défaut : 5s)
- Récupère les événements `PENDING` en lot (50 max par cycle)
- Simule le traitement : 95% succès → `PROCESSED`, 5% échec → retry
- Incrémente `retry_count` à chaque échec
- Après `MAX_RETRIES` échecs consécutifs (défaut : 3) → statut `FAILED`

Pour désactiver le worker : `ENABLE_WORKER=false` dans `.env`

---

## Schéma SQLite

```sql
CREATE TABLE events (
    id              TEXT PRIMARY KEY,   -- UUID v4
    event_type      TEXT NOT NULL,      -- ex: order.created
    source_service  TEXT NOT NULL,      -- ex: order, payment
    payload         TEXT NOT NULL,      -- JSON sérialisé
    status          TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK(status IN ('PENDING','PROCESSED','FAILED')),
    retry_count     INTEGER NOT NULL DEFAULT 0,
    created_at      DATETIME NOT NULL,  -- UTC
    updated_at      DATETIME NOT NULL   -- UTC
);

-- Index pour les filtres fréquents
CREATE INDEX idx_status   ON events(status);
CREATE INDEX idx_type     ON events(event_type);
CREATE INDEX idx_service  ON events(source_service);
CREATE INDEX idx_created  ON events(created_at);
```

---

## Endpoints API

| Méthode | Route | Description |
|---------|-------|-------------|
| `GET` | `/health` | État du service (uptime, version) |
| `GET` | `/metrics` | Statistiques : total, par statut, par type |
| `GET` | `/events` | Liste paginée — filtres : `status`, `event_type`, `source_service` |
| `GET` | `/events/{id}` | Détail complet d'un événement par UUID |
| `POST` | `/events` | Ingestion d'un événement (Order / Payment Service) |
| `POST` | `/internal/events/{id}/ack` | Acquittement interne (Notification Service) |

---

## Variables d'environnement

| Variable | Défaut | Description |
|----------|--------|-------------|
| `DATABASE_URL` | `events.db` | Chemin du fichier SQLite |
| `ENABLE_WORKER` | `true` | Active le worker asyncio |
| `MAX_RETRIES` | `3` | Nombre max de tentatives avant FAILED |
| `WORKER_INTERVAL_SECONDS` | `5` | Fréquence du worker (secondes) |
| `EVENT_MANAGER_URL` | `http://event-manager:8000` | URL de l'Event Manager |
| `POLL_INTERVAL_SECONDS` | `5` | Fréquence de polling du Notification Service |
| `NOTIFICATION_LOG` | `notifications.log` | Chemin du fichier de log |
| `SIMULATOR_INTERVAL` | `1.5` | Délai entre deux événements émis (secondes) |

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
│   │   ├── event_service.py     # CRUD, idempotence, métriques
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
├── .gitignore
└── README.md
```

---

## 5. Limites connues et améliorations possibles

| Limite actuelle | Amélioration envisageable |
|-----------------|--------------------------|
| SQLite non adapté à forte concurrence en écriture | Migrer vers PostgreSQL en production |
| Polling toutes les 5s introduit une latence | Implémenter Webhook Push ou Server-Sent Events |
| Worker et API dans le même process Python | Séparer le worker dans un container dédié |
| Pas d'authentification sur les endpoints | Ajouter API Key ou JWT / OAuth2 |
| Pas de dead letter queue | Créer une table `failed_events` pour analyse post-mortem |
| Logs non structurés | Passer à JSON logging avec `structlog` |
| Pas de versioning des événements | Ajouter une colonne `version TEXT DEFAULT '1.0'` |
