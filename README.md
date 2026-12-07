# Micro-Inventory Sync

[![CI](https://github.com/RadmanBZ/micro-inventory-sync/actions/workflows/ci.yml/badge.svg)](https://github.com/RadmanBZ/micro-inventory-sync/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15-black?logo=next.js)

**Turns Instagram DMs into reserved inventory.** A multi-tenant backend for small social-commerce sellers in Oman and the GCC. It reads customer DMs written in Gulf Arabic or English, uses an LLM to pull out a structured order, and reserves the matching stock so the seller can't oversell.

> **Status:** working backend pipeline with tests. The mobile admin UI is a design prototype on mock data and isn't wired to the API yet (see [Roadmap](#roadmap)).

---

## The problem

Many sellers in the region take orders over Instagram DMs. Orders end up buried in chat threads, the stock count is kept in someone's head, and the same item gets promised to two customers. This service sits behind the Instagram Messaging webhook and keeps an order draft and the stock reservation in sync with each conversation.

## How it works

```mermaid
sequenceDiagram
    participant IG as Instagram (Meta)
    participant API as FastAPI webhook
    participant BG as Background task
    participant LLM as Gemini 2.5 Flash
    participant DB as PostgreSQL

    IG->>API: POST /instagram/webhook (X-Hub-Signature-256)
    API->>API: Verify HMAC signature (reject = 401)
    API-->>IG: 200 accepted (fast ack)
    API->>BG: enqueue payload
    BG->>DB: insert message id (idempotency) + append chat log [1 tx]
    BG->>LLM: full chat history -> structured output (Pydantic schema)
    LLM-->>BG: {customer_name, shipping_address, items[]}
    BG->>DB: SELECT ... FOR UPDATE, release old reservations, reserve stock [1 tx]
```

## Engineering decisions

| Concern | Decision | Why |
|---|---|---|
| **Webhook authenticity** | Verify `X-Hub-Signature-256` (HMAC-SHA256, constant-time compare); fail closed if no secret is configured | An unsigned endpoint would let anyone inject fake orders, burn LLM tokens and lock real stock |
| **Meta retries** | Ack with 200 right away, run the LLM call in a background task | Meta retries slow deliveries. A synchronous LLM call caused duplicate processing |
| **Exactly-once processing** | Store the message `mid` as a primary key in the same transaction as the chat-log append | A redelivered message breaks the key and the whole unit rolls back |
| **Reliable LLM output** | Gemini structured output with a Pydantic `response_schema`, temperature 0.1, and an empty-order fallback on any failure | No free-text parsing. A bad LLM response can never corrupt inventory |
| **Overselling** | Rows locked with `SELECT ... FOR UPDATE`; `available = stock - reserved_stock` is checked before reserving | Two concurrent conversations can't reserve the same last unit |
| **Customer edits the order** | Each new message re-extracts from the full chat, releases the previous reservations, then re-reserves | "Actually make it 1" is handled correctly (covered by tests) |
| **LLM text in SQL** | `LIKE` wildcards in product names are escaped | A product name of `%` would otherwise match the whole catalog |
| **Multi-tenancy** | Every row is scoped by `shop_id`; the shop is resolved from the Instagram page id | One deployment serves many sellers |

## Tech stack

**Backend:** FastAPI (async) · SQLModel / SQLAlchemy 2 · PostgreSQL (asyncpg) or SQLite (aiosqlite) · Google GenAI SDK (Gemini 2.5 Flash) · pytest
**Frontend:** Next.js 15 (App Router) · React 19 · TypeScript · Tailwind CSS
**Ops:** Docker · docker compose · GitHub Actions (ruff, pytest, tsc, next build)

## Quick start

### With Docker

```bash
cp backend/.env.example backend/.env   # add GEMINI_API_KEY and META_APP_SECRET
docker compose up --build
```

- API: http://localhost:8000/docs
- Admin UI (prototype): http://localhost:4000

### Local development

```bash
# backend
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload            # http://127.0.0.1:8000/docs

# frontend
cd frontend
npm ci
npm run dev -- -p 4000                   # http://localhost:4000
```

### Tests

```bash
cd backend
pytest -q          # 17 tests: signature verification, webhook API, order pipeline
ruff check . && ruff format --check .
```

The tests swap the Gemini call for a deterministic stub, so they run offline with no API key. They cover stock reservation, insufficient stock, duplicate deliveries, order edits, LIKE-wildcard input, unknown tenants, and signed vs unsigned webhooks.

## Project structure

```text
backend/
  app/
    api/v1/          # health + Instagram webhook routes
    core/            # settings, HMAC signature verification
    models/          # Shop, Product, Order, OrderItem, ProcessedMessage
    services/        # Gemini extraction, webhook -> order pipeline
  tests/
frontend/
  src/app/           # orders, inventory, settings screens
  src/components/    # UI components
  src/lib/           # types, formatters, mock data
```

## Data model

```mermaid
erDiagram
    SHOP ||--o{ PRODUCT : owns
    SHOP ||--o{ ORDER : receives
    ORDER ||--o{ ORDER_ITEM : contains
    PRODUCT ||--o{ ORDER_ITEM : "reserved by"
    PRODUCT { int stock int reserved_stock }
    ORDER { string status string raw_chat_log }
    PROCESSED_MESSAGE { string message_id PK }
```

## Roadmap

- [x] Multi-tenant data model and async API
- [x] Gemini structured-output order extraction (Gulf Arabic + English)
- [x] Signed, idempotent, non-blocking Instagram webhook
- [x] Test suite and CI
- [ ] Wire the admin UI to the API (orders inbox, confirm/cancel, which commits reserved stock)
- [ ] Alembic migrations (tables are currently created with `create_all`)
- [ ] Encrypt per-shop integration credentials at rest
- [ ] Persistent job queue (e.g. ARQ/Redis) instead of in-process background tasks
- [ ] Extraction eval set: labelled Gulf-Arabic DM threads with precision/recall per field
- [ ] Reservation expiry for abandoned conversations
- [ ] OpenSooq listing sync

## License

MIT
