# Architecture — Twiggy Genie

This document describes the system architecture, data model, and key engineering trade-offs for **Twiggy Genie**.

---

## 1. System Architecture Diagram

```mermaid
flowchart LR
    subgraph Client["Frontend (React + Vite SPA)"]
        UI["Pages & Components\n(Discover, Restaurant, Orders, Profile, Genie)"]
        API["api.ts\n(REST + SSE client)"]
    end

    subgraph External["External MCP Clients / Eval Harness"]
        EVAL["Automated Tests / Claude / MCP Client"]
    end

    subgraph Backend["FastAPI Backend (backend/app/main.py — WEB_CONCURRENCY=4)"]
        REST["REST API (/api/*)\nauth, eval, restaurants, search,\ncart, orders, chat, memory, metrics"]
        MCP["MCP Server (/mcp)\nStreamable HTTP + Bearer JWT\n(14 tools)"]
        AGENT["Twiggy Genie Agent\ngenie.py + llm_factory.py + tracing.py\nPII + Summarization + HITL + Circuit Breaker"]
        GUARD["Services & Guardrails\n3-signal Hybrid Search (RRF),\ndiet/allergen filter, NFKC sanitizer,\natomic conditional UPDATE"]
        MW["Middleware\nJSON logging (request_id),\nRedis Cache-Aside, Lua Rate Limiter,\nPrometheus Metrics"]
    end

    subgraph Infra["Persistence, Cache, Observability & LLMs"]
        PG[("PostgreSQL (pgvector + pg_trgm)\n10 app tables + Alembic (0001..0004) +\nLangGraph checkpoint & store")]
        REDIS[("Redis 7\nCache-Aside + Lua Rate Limiter\n+ Query Embedding Cache (24h)")]
        OBS["Prometheus (:9090)\n+ Grafana (:3000)\n8-panel Overview Dashboard"]
        LLM["LLM & Embedding Providers\nGroq / OpenRouter / Cloudflare Workers AI\n(fallback + circuit breaker)"]
        LS["LangSmith\n(Optional tracing & evals)"]
    end

    UI --> API
    API -- "HTTPS JSON / SSE\nAuthorization: Bearer JWT" --> MW
    MW --> REST
    EVAL -- "POST /api/eval/token" --> REST
    EVAL -- "MCP Streamable HTTP\nAuthorization: Bearer JWT" --> MCP
    REST --> GUARD
    REST --> AGENT
    REST --> REDIS
    MW --> REDIS
    OBS -- "scrape /metrics (15s)" --> REST
    AGENT -- "StreamableHttpTransport\n(MCP_SERVER_URL + Bearer JWT)" --> MCP
    AGENT --> LLM
    GUARD --> LLM
    AGENT -. "traces" .-> LS
    AGENT --> PG
    MCP --> GUARD
    GUARD --> PG
```

### Order Confirmation & Human-in-the-Loop (HITL) Flow

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend (GeniePanel)
    participant API as POST /api/chat/stream
    participant Agent as Genie Agent (LangGraph)
    participant MCP as MCP Server (/mcp)
    participant DB as PostgreSQL

    User->>FE: "Order the butter paneer"
    FE->>API: SSE stream request + Bearer JWT
    API->>Agent: stream_genie(thread_id, message)
    Agent->>MCP: preview_order()
    MCP->>DB: Validate cart & guardrails, create Confirmation (hash, TTL)
    MCP-->>Agent: { confirmation_id, total, eta_minutes }
    Agent->>MCP: place_order(confirmation_id)
    Note over Agent: HumanInTheLoopMiddleware pauses BEFORE tool execution
    Agent-->>FE: SSE event: interrupt (pending_action, confirmation_id)
    User->>FE: Clicks "Place order"
    FE->>API: POST /api/chat/resume/stream (decision: "approve")
    API->>Agent: Command(resume={"decisions": [{"type": "approve"}]})
    Agent->>MCP: place_order(confirmation_id)
    MCP->>DB: Verify confirmation unused/unexpired/hash matches, create Order
    MCP-->>Agent: OrderOut (PLACED)
    Agent-->>FE: SSE event: token / done (reply + tool_calls)
```

---

## 2. Data Model

All relational tables are defined via SQLModel in [`backend/app/core/tables.py`](backend/app/core/tables.py).

```mermaid
erDiagram
    restaurants ||--o{ dishes : "has menu"
    users ||--o| carts : "owns"
    carts ||--o{ cart_items : "contains"
    users ||--o{ confirmations : "creates"
    users ||--o{ orders : "places"
    confirmations ||--o| orders : "authorizes (unique)"
    orders ||--o{ order_items : "snapshots"
    users ||--o{ chat_threads : "owns"
    chat_threads ||--o{ chat_messages : "contains"

    restaurants {
        text id PK
        text name
        text city "indexed"
        text cuisine
        text description
        float lat
        float lng
        float rating
        text open_hours
        bool is_open
        int price_band "CHECK 1..4"
    }

    dishes {
        text id PK
        text restaurant_id FK
        text name
        text veg_type "CHECK veg|egg|nonveg"
        bool jain_friendly
        int spice_level "CHECK 0..5"
        text[] allergens "PG ARRAY"
        int price
        int prep_minutes
        float rating
    }

    users {
        text id PK
        text email "unique, indexed"
        text password_hash "Argon2"
        text address "nullable"
        text city
        float lat "nullable"
        float lng "nullable"
        text diet "veg|jain|eggetarian|nonveg"
        json allergens
        int budget "default 500"
    }

    carts {
        text id PK
        text user_id FK "unique"
        text restaurant_id "nullable"
    }

    cart_items {
        text id PK
        text cart_id FK
        text dish_id
        int quantity
    }

    confirmations {
        text id PK
        text user_id FK
        text cart_hash
        float total
        timestamptz expires_at
        timestamptz used_at "nullable"
    }

    orders {
        text id PK
        text user_id FK "indexed"
        text restaurant_id
        text confirmation_id FK "unique"
        text status "default PLACED"
        float total
        int eta_minutes
        timestamptz created_at
    }

    order_items {
        text id PK
        text order_id FK
        text dish_id
        text name "snapshot"
        float price "snapshot"
        int quantity
    }

    chat_threads {
        text id PK
        text user_id FK "indexed"
        text title "nullable"
        timestamptz created_at
        timestamptz updated_at
    }

    chat_messages {
        text id PK
        text thread_id FK "indexed"
        text role "user|assistant"
        text content
        json tool_calls
        json recommended_dish_ids
        json recommended_dishes
        timestamptz created_at
    }
```

### Additional LangGraph Persistence Tables (managed automatically)
- **Checkpointer (`AsyncPostgresSaver` in `prod`):** stores paused/resumable graph state per `user_id:thread_id` so HITL approvals work across serverless requests. In `dev`, `InMemorySaver` is used for zero-setup speed.
- **Preference Store (`AsyncPostgresStore`):** stores cross-thread JSON taste preferences under namespace `("users", user_id, "preferences")` (capped at 30 per user). Combined with aggregated signals from past non-cancelled orders in `memory.py`.

### Integrity & Safety Highlights
- `cart_items` enforces `UNIQUE(cart_id, dish_id)` and cascades on cart deletion.
- `orders.confirmation_id` is `UNIQUE` and linked to `confirmations.id`, preventing double-ordering from a replayed confirmation ID.
- `order_items` stores `name` and `price` snapshots at purchase time so later menu updates never mutate historical receipts.
- `dishes` enforces DB-level `CHECK` constraints for `veg_type`, `spice_level` (`0..5`), and `restaurants.price_band` (`1..4`).

---

## 3. Key Design Decisions & Trade-offs

| Decision | Choice | Why | Trade-off |
| --- | --- | --- | --- |
| **MCP deployment topology** | Mount `/mcp` inside the same FastAPI app (`stateless_http=True`, `json_response=True`) | Single deployable unit, shared DB engine/auth/services, and works in serverless environments without sticky sessions. | Agent calls `/mcp` over HTTP (`MCP_SERVER_URL`), adding a small loopback/network hop and requiring explicit `TransportSecuritySettings` `allowed_hosts` to avoid `421 Misdirected Request`. |
| **Order safety & concurrency** | Two-step `preview_order` → `place_order(confirmation_id)` + **atomic conditional `UPDATE confirmations SET used_at = :ts WHERE ... AND used_at IS NULL RETURNING ...`** + LangGraph HITL | Prevents LLM hallucinations, prompt injection, stale carts (`cart_hash` + TTL), and concurrent double-order race conditions (`409 Conflict`). | Adds one extra round-trip and requires checkpointer persistence to resume after user approval. |
| **Multi-worker scaling & boot safety** | Parameterized `WEB_CONCURRENCY` (`4` in Compose, default `1`) + `pg_try_advisory_lock`-serialized startup with 15s bounded retry (`AsyncExitStack`) | Eliminates single-worker event-loop queuing (**9.1× faster** browse `p95`, **1.7–1.85×** stress RPS) and prevents `AccessExclusiveLock` DDL deadlocks when 4 workers boot simultaneously. | Multiplies RAM and DB connection pools (`workers × pool_size`); per-worker Prometheus counters require `PROMETHEUS_MULTIPROC_DIR` for unified multi-worker scrapes. |
| **Caching & rate limiting** | Fail-open **Redis 7** Cache-Aside (safety-scoped SHA-256 keys: `diet`, sorted `allergens`, rounded `loc`) + atomic Lua fixed-window rate limiter (`INCR` + `EXPIRE`) | Offloads **99.0–99.4%** of browse traffic from Postgres and prevents brute-force/LLM-cost abuse consistently across stateless workers (`429` + `Retry-After`). | Adds Redis dependency; both fail open by design so a Redis outage never takes down ordering. |
| **3-signal hybrid search** | Exact SQL + Fuzzy `pg_trgm` GIN + Semantic `pgvector` HNSW (`vector(1024)`) fused via weighted **RRF**, followed by **deterministic safety post-filters** | Lifted Hit@5 **`22.0% → 88.0%`** (4.0×) and MRR **`0.220 → 0.823`** (3.7×) on a 50-query benchmark (incl. Hinglish/typos) with **0 safety leaks**. | Embedding call adds network latency on cache miss (mitigated with 24h Redis vector caching). |
| **LLM reliability & cost control** | 3-state `CircuitBreaker` (`CLOSED/OPEN/HALF_OPEN`) + provider fallback + `SummarizationMiddleware` (`TWIGGY_SUMMARY_PROMPT`) + Prometheus TTFT/tokens/cost metrics | Protects chat availability when a primary LLM provider degrades/429s and caps context-window growth on long threads. | Requires separate config for cheap summary model vs. primary reasoning model. |
| **Server-side guardrails & injection defense** | Diet/Jain/allergen/order-cap checks in services + NFKC Unicode normalization, invisible-char stripping, and expanded injection regexes (`test_prompt_injection.py`) | Guarantees unsafe dishes and poisoned restaurant descriptions are blocked even if the LLM ignores system instructions. | Prompt/tool errors must be surfaced clearly so the model recovers gracefully instead of retrying endlessly (mitigated by `ToolCallLimitMiddleware`). |
| **Cross-thread semantic memory** | LangGraph `AsyncPostgresStore` with cached embeddings + cosine top-K retrieval (`top_k=5`) + `BackgroundTasks` preference extraction (`status="candidate"`) | Personalizes replies without blowing up prompt tokens; never blocks SSE response latency. | Exact in-Python cosine scan works cleanly up to the 30-preference cap per user (no vector index needed for store). |
| **Schema management** | **Alembic** migrations (`0001..0004`: search indexes, `pgvector`, `pg_trgm`, `vector(1024)` resize), excluding LangGraph-managed tables | Repeatable, versioned schema evolution tested in CI against `pgvector/pgvector:pg16`. | `create_all` remains only as a `dev`-mode fallback; `SEED_ON_STARTUP` defaults to `false` in `prod` and Compose. |
| **Observability & error contracts** | Structured JSON logs (`ContextVar` `request_id`), pure `{ error: { code, message, request_id } }` envelope, Prometheus `/metrics`, provisioned Grafana dashboard | Low-cardinality p50/p95/p99 HTTP + LLM TTFT/cost/fallback visibility and consistent API error handling. | On Vercel serverless, in-memory Prometheus counters reset on cold starts; continuous scraping runs in Docker/VM deployments. |
| **REST prefixing** | All REST routes under `/api`, `/mcp` at root, `/health` at both `/health` and `/api/health` | Matches the required evaluation contract (`POST /api/eval/token` + `/mcp`) and aligns Vite/Nginx proxies cleanly with production URLs. | Requires `VITE_API_BASE_URL` to include `/api`. |
| **Test token endpoint** | `POST /api/eval/token` enabled in `prod` | Required by the automated evaluation harness to create fresh per-profile users and Bearer JWTs. | Publicly allows creating disposable test user accounts; acceptable for this demo/eval scope, though a production consumer app would gate it behind an API key or disable it. |
| **Checkpointer by env** | `InMemorySaver` in `dev`, `AsyncPostgresSaver` in `prod` | Fast local iteration without extra setup; durable cross-instance HITL state in production. | Dev threads lose LangGraph checkpoint state on server restart (UI messages still load from `chat_messages`). |
| **Cross-thread memory** | LangGraph `AsyncPostgresStore` (JSON) + SQL order taste summary | Flexible key/value preference storage decoupled from schema migrations, plus deterministic history signals from real orders. | No vector/semantic search yet; bounded to 30 preferences per user to keep prompt context small. |
| **Schema management** | `SQLModel.metadata.create_all` + idempotent `ALTER TABLE` + `SEED_ON_STARTUP` flag (`true` in `dev`, `false` in `prod`) | Zero-friction bootstrap on fresh DBs without maintaining a migration toolchain, while avoiding slow re-seeding on every prod cold start. | Less structured than Alembic for complex destructive schema migrations or rollbacks. |
| **Streaming & fallbacks** | SSE streaming (`/api/chat/stream`, `/api/chat/resume/stream`) with `AIMessage` fallback | Fast time-to-first-token UX and real-time tool-call traces, while handling providers that return non-chunked messages on resume. | Frontend must carefully handle stream state transitions (loading vs empty fallback vs error events). |
| **Order lifecycle** | Simulated progression (`simulator.py`) | Delivers realistic order tracking/cancellation UX without external courier/payment dependencies. | No real payment gateway or live driver GPS updates. |
| **Hosting** | Vercel (frontend SPA + backend Python serverless) with Docker Compose fallback | Zero-ops deploys directly from GitHub with built-in HTTPS, while keeping local/containerized deployments portable. | Serverless cold starts and function timeouts require care with DB pooling and `MCP_SERVER_URL`; Vite JS bundle is >500 kB (code-splitting is a future optimization). |
