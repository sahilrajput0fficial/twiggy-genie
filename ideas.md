# Twiggy Genie — Production Readiness Roadmap (`ideas.md`)

> Goal: Transform **Twiggy Genie** from a working skeleton into a **production-ready, resume-worthy** project for **Backend Engineering** and **Applied AI Engineering** roles—with measurable benchmarks, real reliability patterns, and deep understanding of every layer.

---

## Current Baseline (Already Built)
- FastAPI backend + React/Vite frontend + PostgreSQL
- Mounted MCP server (`/mcp`, Streamable HTTP + Bearer JWT)
- LangChain/LangGraph Genie agent with `HumanInTheLoopMiddleware` (HITL approval for `place_order`), `PIIMiddleware`, `ModelCallLimitMiddleware`, and `ToolCallLimitMiddleware`
- SSE streaming chat (`/api/chat/stream`, `/api/chat/resume/stream`)
- Cross-thread preference memory (`AsyncPostgresStore`) + prod checkpointer (`AsyncPostgresSaver`)
- Server-side safety guardrails (diet, Jain, allergen, open status, order cap, basic regex injection stripping)
- Initial eval scripts (`backend/scripts/run_eval.py`, `semantic_evaluator.py`)
- Docker Compose + Vercel deployment configs

---

## Quick Cleanup (Fix Before Adding Features)

- [x] **Remove duplicate `_collect_trace` in `backend/app/agent/genie.py`**
  - Currently defined twice (lines ~172 and ~236); the second silently shadows the first and scans the entire message history instead of just the current turn.
  - Also clean up unused imports/helpers (`SummarizationMiddleware` until wired up, `_pending_action`, `_payload`).
- [x] **Fix race condition in `backend/app/services/orders.py` (`place_order`)**
  - Implemented Option B: atomic conditional `UPDATE confirmations SET used_at = :ts WHERE ... AND used_at IS NULL AND expires_at >= :ts RETURNING id, cart_hash`, diagnostic fallback `SELECT` on failure path, rollback on downstream validation/write errors, and `IntegrityError` → `OrderConflictError` (`409 Conflict`).
- [ ] **Replace in-memory sorting/pagination in `backend/app/services/search.py`**
  - `search_restaurants` and `search_dishes` currently load all matching rows into Python, compute distance/sort, and slice `[offset : offset + limit]`.
  - Move filtering/sorting/pagination to PostgreSQL where possible.
- [ ] **Gate `POST /api/eval/token` in production**
  - Currently publicly accessible in `prod` and can create disposable user accounts. Protect behind a feature flag or API key when not running automated evals.

---

## Phase 1: Production Backend Foundations

| Status | Feature | What to Build | Why It Matters (Resume Signal) |
| --- | --- | --- | --- |
| [x] | **Database Migrations (Alembic)** | Replaced `create_all` + inline `ALTER TABLE` in `backend/app/main.py` with versioned Alembic migrations (`0001_initial_schema`, `0002_add_search_indexes`), excluding LangGraph-managed tables from autogenerate. | Zero-downtime schema evolution, repeatable deployments, query performance. |
| [ ] | **Idempotency & Concurrency** | Add `SELECT ... FOR UPDATE` on `confirmations` in `place_order`, support `Idempotency-Key` header on checkout/order routes, and map DB `IntegrityError` → clean `409 Conflict`. | Safe payment/order semantics under retries and concurrent traffic. |
| [x] | **Redis Caching** | Added `redis:7-alpine` to `docker-compose.yaml`, fail-open Cache-Aside helper (`backend/app/core/cache.py`), and safety-scoped caching (`X-Cache: HIT/MISS`) on `GET /api/restaurants` and `GET /api/restaurants/{id}/menu`. | Reduced DB load, faster p95 latency, cache-aside pattern. |
| [x] | **Rate Limiting** | Atomic Redis Fixed Window rate limiter (`backend/app/core/rate_limit.py` using Lua `INCR` + `EXPIRE`), fail-open, `429` + `Retry-After` preserved through `errors.py`, wired onto auth and chat routes + unit tests. | LLM cost protection, abuse prevention, API resilience. |
| [ ] | **Async Background Jobs & Webhooks** | Replace pull-based `simulator.advance()` (note `# webhook` stub in `orders.py`) with a background worker (ARQ / Celery / FastAPI worker) + HMAC-signed outbound webhook delivery with exponential backoff retries. | Event-driven architecture, decoupled reliability. |
| [ ] | **Real-Time Order Updates** | Push order status transitions (`PLACED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`) over SSE or WebSocket instead of polling. | Real-time backend communication. |
| [x] | **Observability Stack** | Structured JSON logs with `request_id` (`backend/app/core/logging.py`) + Prometheus `/metrics` (`backend/app/core/metrics.py` with HTTP counters, latency histogram, cache hit/miss, and `429` counters using low-cardinality route templates). *(Grafana/OpenTelemetry optional later.)* | p50/p95/p99 latency tracking, error budgets, traceable agent turns. |
| [x] | **Standardized Error Handling** | Global FastAPI exception handlers (`backend/app/core/errors.py`) returning pure `{ error: { code, message, request_id } }` envelope without leaking stack traces; `frontend/src/lib/api.ts` updated to read `error.message`. | Clean API contracts and easier debugging. |
| [x] | **Automated Testing & CI/CD** | Added `pytest` suite (36 passing unit/API tests + Postgres-gated `ThreadPoolExecutor` concurrency test in `backend/tests/`) and `.github/workflows/ci.yml` (ephemeral Postgres 16 container + `alembic upgrade head` + pytest + frontend build). | Engineering discipline and safe refactoring. |

---

## Phase 2: Applied AI Engineering Upgrades

- [ ] **Hybrid Semantic Search (`pgvector` + FTS/Trigram + RRF)**
  - Upgrade `backend/app/services/search.py` from `ILIKE` substring matching.
  - Add `pgvector` embeddings on `dishes` & `restaurants` + PostgreSQL Full-Text Search / `pg_trgm` for typos.
  - Fuse rankings with **Reciprocal Rank Fusion (RRF)**, followed by **hard deterministic post-filters** for diet, Jain, allergens, open status, and budget.
  - Benchmark **Recall@K / MRR / NDCG** against the `ILIKE` baseline.

- [ ] **Semantic Long-Term Memory + Auto-Extraction**
  - Upgrade `backend/app/services/memory.py` so `AsyncPostgresStore` retrieves only *relevant* preferences per query using vector similarity (instead of dumping all 30 into every prompt).
  - Add an async background preference-extraction job after completed chat turns/orders with confidence scores, deduplication, and user-facing confirm/forget controls.

- [ ] **LLM Reliability, Routing & Cost Management**
  - **Provider fallback & retry**: Exponential backoff with jitter on Groq `429`/timeout → automatic fallback to OpenRouter (plus a simple circuit breaker).
  - **Tiered model routing**: Small/fast model for intent classification, summarization, and memory extraction; larger model only for complex multi-tool reasoning.
  - **Context window management**: Wire up `SummarizationMiddleware` (already imported in `genie.py`) so long threads stay fast and within token budgets.
  - **Token, latency & cost telemetry**: Persist prompt tokens, completion tokens, estimated USD cost, TTFT, and tool-call counts per turn.

- [ ] **LLM Evaluation Suite as a CI Gate**
  - Expand `backend/scripts/run_eval.py` and `semantic_evaluator.py` into a versioned regression suite covering:
    - **Safety & Guardrail compliance** (zero allergen/diet leaks, adversarial prompt-injection tests beyond regex)
    - **Tool-call accuracy & HITL adherence** (never skips `preview_order`, never calls `place_order` without approval)
    - **Groundedness** (never hallucinates dish IDs, prices, or restaurant availability)
  - Track pass rates across prompt and model versions.

- [ ] **Safety-Scoped Semantic Caching**
  - Cache frequent read-only discovery queries/answers keyed by `(city, diet, normalized_allergen_hash, query_embedding)` so unsafe dishes can never leak across user profiles.

- [ ] **Layered Prompt-Injection Defense**
  - Strengthen `sanitize_restaurant_description` in `backend/app/services/guardrails.py` with explicit data/instruction separation, strict structured-output validation, and adversarial eval test cases.

---

## Phase 3: High-Impact Differentiators (Pick 1–2)

- [ ] **Admin / Eval & AI Telemetry Dashboard (Frontend)**
  - Show p50/p95 latency, token cost per request, guardrail block rate, cache hit rate, and eval run history over time.
- [ ] **Smart Group Ordering / Multi-Constraint Meal Planner**
  - Example: *"Order dinner for 4 under ₹1,500 — 2 Jain, 1 nut allergy, 1 high-protein"* combining constraint satisfaction with MCP tool calling.
- [ ] **Payment Sandbox Integration (Razorpay / Stripe Test Mode)**
  - Replace simulated checkout with real webhook-verified payment state transitions (`PENDING_PAYMENT` → `PAID` → `PLACED` → `FAILED`).

---

## Recommended Build Order

1. **Step 1 — Stability & Quality:** Cleanup bugs (`_collect_trace`, `place_order` row lock, gate `/api/eval/token`), add **Alembic**, write **pytest suite**, add **GitHub Actions CI**.
2. **Step 2 — AI Core Upgrade:** Implement **`pgvector` + FTS hybrid search (RRF)** and benchmark Recall@K vs `ILIKE`.
3. **Step 3 — Production Infra:** Add **Redis** (caching + rate limiting), **structured logging + OpenTelemetry + Prometheus**, and **LLM fallback + token-cost tracking**.
4. **Step 4 — Evals & Memory:** Expand eval suite into a regression gate, wire up `SummarizationMiddleware`, and add semantic memory retrieval + async preference extraction.
5. **Step 5 — Differentiator & Docs:** Build 1–2 Phase 3 features, then update `ARCHITECTURE.md` and `README.md` with real benchmark numbers.

---

## Resume Metrics Log (Fill In as We Build)

| Metric | Baseline | Target | Achieved |
| --- | --- | --- | --- |
| Search Recall@5 (natural-language queries) | TBD | +25–40% vs `ILIKE` | TBD |
| Browse/Menu API p95 latency | TBD | < 50ms (cached) | TBD |
| Safety / Allergen leak rate (eval suite) | TBD | 0% | TBD |
| Tool-call & HITL compliance rate | TBD | > 98% | TBD |
| Concurrent double-order protection | Unprotected race | 100% clean `409` | TBD |
| Avg LLM cost / turn | TBD | Tracked & reduced via routing | TBD |
| Automated test coverage (backend core/services) | 0% | > 75% | TBD |
