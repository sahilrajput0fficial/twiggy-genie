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

    subgraph Backend["FastAPI Backend (backend/app/main.py)"]
        REST["REST API (/api/*)\nauth, eval, restaurants, search,\ncart, orders, chat, memory"]
        MCP["MCP Server (/mcp)\nStreamable HTTP + Bearer JWT\n(14 tools)"]
        AGENT["Twiggy Genie Agent\nLangChain + MCPAdapter\nPII + Limit + HITL Middleware"]
        GUARD["Services & Guardrails\ndiet/allergen filter, order cap,\ncart hashing, confirmation TTL"]
    end

    subgraph Infra["Persistence & LLMs"]
        PG[("PostgreSQL\n10 app tables +\nLangGraph checkpoint & store")]
        LLM["LLM Provider\nGroq / OpenRouter"]
        LS["LangSmith\n(Optional tracing & evals)"]
    end

    UI --> API
    API -- "HTTPS JSON / SSE\nAuthorization: Bearer JWT" --> REST
    EVAL -- "POST /api/eval/token" --> REST
    EVAL -- "MCP Streamable HTTP\nAuthorization: Bearer JWT" --> MCP
    REST --> GUARD
    REST --> AGENT
    AGENT -- "StreamableHttpTransport\n(MCP_SERVER_URL + Bearer JWT)" --> MCP
    AGENT --> LLM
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
| **Order safety** | Two-step `preview_order` → `place_order(confirmation_id)` + LangGraph `HumanInTheLoopMiddleware` | Protects against LLM hallucinations, prompt injection, stale carts (via `cart_hash` + `expires_at`), and replayed requests (`used_at` + unique FK). | Adds one extra round-trip and requires checkpointer persistence to resume after user approval. |
| **Server-side guardrails** | Diet, Jain, allergen, open-status, and order-cap checks inside services (not just prompts) | Guarantees unsafe dishes and over-cap orders are blocked even if the LLM ignores system instructions. | Prompt/tool errors must be surfaced clearly so the model recovers gracefully instead of retrying endlessly (mitigated by `ToolCallLimitMiddleware`). |
| **REST prefixing** | All REST routes under `/api`, `/mcp` at root, `/health` at both `/health` and `/api/health` | Matches the required evaluation contract (`POST /api/eval/token` + `/mcp`) and aligns Vite/Nginx proxies cleanly with production URLs. | Requires `VITE_API_BASE_URL` to include `/api`. |
| **Test token endpoint** | `POST /api/eval/token` enabled in `prod` | Required by the automated evaluation harness to create fresh per-profile users and Bearer JWTs. | Publicly allows creating disposable test user accounts; acceptable for this demo/eval scope, though a production consumer app would gate it behind an API key or disable it. |
| **Checkpointer by env** | `InMemorySaver` in `dev`, `AsyncPostgresSaver` in `prod` | Fast local iteration without extra setup; durable cross-instance HITL state in production. | Dev threads lose LangGraph checkpoint state on server restart (UI messages still load from `chat_messages`). |
| **Cross-thread memory** | LangGraph `AsyncPostgresStore` (JSON) + SQL order taste summary | Flexible key/value preference storage decoupled from schema migrations, plus deterministic history signals from real orders. | No vector/semantic search yet; bounded to 30 preferences per user to keep prompt context small. |
| **Schema management** | `SQLModel.metadata.create_all` + idempotent `ALTER TABLE` + `SEED_ON_STARTUP` flag (`true` in `dev`, `false` in `prod`) | Zero-friction bootstrap on fresh DBs without maintaining a migration toolchain, while avoiding slow re-seeding on every prod cold start. | Less structured than Alembic for complex destructive schema migrations or rollbacks. |
| **Streaming & fallbacks** | SSE streaming (`/api/chat/stream`, `/api/chat/resume/stream`) with `AIMessage` fallback | Fast time-to-first-token UX and real-time tool-call traces, while handling providers that return non-chunked messages on resume. | Frontend must carefully handle stream state transitions (loading vs empty fallback vs error events). |
| **Order lifecycle** | Simulated progression (`simulator.py`) | Delivers realistic order tracking/cancellation UX without external courier/payment dependencies. | No real payment gateway or live driver GPS updates. |
| **Hosting** | Vercel (frontend SPA + backend Python serverless) with Docker Compose fallback | Zero-ops deploys directly from GitHub with built-in HTTPS, while keeping local/containerized deployments portable. | Serverless cold starts and function timeouts require care with DB pooling and `MCP_SERVER_URL`; Vite JS bundle is >500 kB (code-splitting is a future optimization). |
