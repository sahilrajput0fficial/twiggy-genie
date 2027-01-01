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

- [x] **Hybrid Semantic Search (`pgvector` + FTS/Trigram + RRF)**
  - Upgraded `backend/app/services/search.py` from `ILIKE` substring matching to 3-signal hybrid search (Exact SQL + Fuzzy `pg_trgm` GIN + Semantic `pgvector` HNSW, `vector(1024)` via Alembic `0003`/`0004`).
  - Fused rankings with weighted **Reciprocal Rank Fusion (RRF)**, followed by **hard deterministic post-filters** for diet, Jain, allergens, open status, and budget.
  - Benchmarked with `scripts/benchmark_search.py` (50 labeled queries incl. Hinglish/slang & adversarial safety): **Hit@5 `22.0% → 88.0%` (4.0×)**, **MRR `0.220 → 0.823` (3.7×)**, **0% safety leaks**!

- [x] **Semantic Long-Term Memory + Auto-Extraction**
  - Upgraded `backend/app/services/memory.py` with cached preference embeddings + exact in-Python cosine similarity top-K retrieval (`top_k=5`), stripping vectors from API responses, with graceful recency fallback.
  - Added `backend/app/services/memory_extractor.py` running via FastAPI `BackgroundTasks` on `/chat` and `/chat/stream` using the cheap summary model to save implicit taste signals as `status="candidate"` (`confirmed=False`).

- [ ] **LLM Reliability, Routing & Cost Management**
  - [x] **Provider fallback & circuit breaker**: Refactored into `backend/app/agent/llm_factory.py` + `backend/app/core/llm_resilience.py` (`CLOSED/OPEN/HALF_OPEN`, 3-failure threshold, 30s cooldown, immediate failover, retry on fallback, unit tested).
  - [x] **Token, TTFT & cost telemetry**: Split `backend/app/agent/tracing.py`, added Prometheus `twiggy_llm_ttft_seconds`, `twiggy_llm_tokens_total`, `twiggy_llm_cost_usd_total`, and `twiggy_llm_fallbacks_total`.
  - [ ] **Tiered model routing**: Small/fast model for intent classification, summarization, and memory extraction; larger model only for complex multi-tool reasoning.
  - [x] **Context window management**: Wired up `SummarizationMiddleware` (`trigger=[("tokens", 4000), ("messages", 20)]`, `keep=("messages", 8)`) with food-specific `TWIGGY_SUMMARY_PROMPT` and dedicated `get_summary_model(fallback_model)` for tiered model routing.

- [ ] **LLM Evaluation Suite as a CI Gate**
  - Expand `backend/scripts/run_eval.py` and `semantic_evaluator.py` into a versioned regression suite covering:
    - **Safety & Guardrail compliance** (zero allergen/diet leaks, adversarial prompt-injection tests beyond regex)
    - **Tool-call accuracy & HITL adherence** (never skips `preview_order`, never calls `place_order` without approval)
    - **Groundedness** (never hallucinates dish IDs, prices, or restaurant availability)
  - Track pass rates across prompt and model versions.

- [ ] **Safety-Scoped Semantic Caching**
  - Cache frequent read-only discovery queries/answers keyed by `(city, diet, normalized_allergen_hash, query_embedding)` so unsafe dishes can never leak across user profiles.

- [x] **Layered Prompt-Injection Defense**
  - Upgraded `sanitize_restaurant_description()` in `backend/app/services/guardrails.py` with NFKC Unicode normalization, invisible/control character stripping, and broadened injection/delimiter/poisoning patterns (`<|im_start|>`, `[INST]`, `SYSTEM:`, XML breakouts, competitor closure).
  - Added CI-run red-team suite `backend/tests/test_prompt_injection.py` (15 adversarial payloads + 5 benign false-positive checks + control-char stripping).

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
| Search Hit@5 (50-query benchmark) | 22.0% (`ILIKE`) | +25–40% vs `ILIKE` | **88.0%** (`+66pp`, 4.0×) |
| Search MRR (50-query benchmark) | 0.220 (`ILIKE`) | > 0.700 | **0.823** (3.7×) |
| Search Exact / Typo / Semantic / Hinglish / Safety Hit@5 | 90% / 0% / 0% / 0% / 20% | > 70% | **100% / 90% / 100% / 70% / 80%** |
| Browse/Menu API p95 latency (k6 load test, 100 VUs + 5 searches/s) | ~1,000ms (cold Postgres) | < 300ms (100 VUs) | **33.95 ms** (`4` workers; down from `308.84ms` on `1` worker — **9.1× faster**, `p99=144.81ms`) |
| Redis Cache Hit Ratio (k6 load test, 16,075 reqs) | 0% | > 70% | **99.40%** (`15,979 / 16,075`) |
| Hybrid Search p95 latency (k6 load test, 5 req/s under load) | — | < 2,500ms | **1.58 s** (`4` workers; down from `2.47s` on `1` worker, `med=726.5ms`, `0%` errors) |
| Rate-Limiter E2E (`k6` burst + `pytest`) | Unprotected | 100% pass | **41/41 checks** (`429` blocked in `4.67ms`) |
| Spike Test (`k6`, `10 → 200 → 10` VUs, 27,012 reqs) | — | `p(95)<1s`, `<5%` err | **`p(95)=110.09ms`**, **`p(99)=487.05ms`**, **`0.00%` err**, **`192.4 req/s`** (`4` workers; down from `p95=791.6ms`, `126.1 req/s` on `1` worker — **7.2× faster p95**) |
| Stress Test (`k6`, `50 → 400 → 0` VUs, 56,462 reqs) | — | Find breaking point | **`331.96 req/s`**, **`p95=935.74ms`**, **`p99=1.13s`**, **`0.00%` err**, **`99.00%` cache hit** (`4` workers; up from `179.4 req/s`, `p95=2.17s` on `1` worker — **1.85× RPS, -57% p95**) |
| Safety / Allergen leak rate (eval + search benchmark) | 0% | 0% | **0% (0 leaks)** |
| Tool-call & HITL compliance rate | TBD | > 98% | TBD |
| Concurrent double-order protection | Unprotected race | 100% clean `409` | **Atomic conditional `UPDATE` + CI test** |
| Avg LLM cost / turn | TBD | Tracked & reduced via routing | **Tracked (Prometheus + Grafana)** |
| Automated test suite (backend) | 0 tests | > 75% core | **81 passing tests + Postgres CI + 4 k6 scripts** |
