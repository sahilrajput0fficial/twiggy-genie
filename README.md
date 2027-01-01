# Twiggy Genie

A full-stack food discovery and ordering platform with an AI assistant (**Twiggy Genie**) powered by FastAPI, MCP (Model Context Protocol), LangChain/LangGraph, PostgreSQL, and React + Vite.

- **Live Frontend:** `https://twiggy-genie-v.vercel.app`
- **Live Backend:** `https://twiggy-backend-mu.vercel.app`
- **REST API base:** `/api` (health also available at `/health`)
- **MCP Endpoint:** `/mcp` (Streamable HTTP, Bearer JWT auth per user)

---

## Tech Stack

- **Backend:** Python 3.13, FastAPI, Uvicorn (`WEB_CONCURRENCY`), SQLModel / SQLAlchemy, **Alembic**, PostgreSQL (`psycopg`, **`pgvector` HNSW**, **`pg_trgm`**), **Redis 7** (Cache-Aside + atomic Lua rate limiting), Argon2 + PyJWT, MCP (`mcp` + `fastmcp`)
- **Applied AI:** LangChain (`langchain[mcp]`, `langchain-groq`, `langchain-openai`), LangGraph (`AsyncPostgresSaver`, `AsyncPostgresStore`), Cloudflare Workers AI / OpenAI-compatible 1024-dim embeddings, `SummarizationMiddleware`, LLM circuit breaker & fallback routing
- **Observability & Testing:** Structured JSON logging (`request_id`), **Prometheus** (`/metrics`), **Grafana** (8-panel provisioned dashboard), **`pytest`** (81 unit/API/E2E/red-team tests + Postgres CI), **`k6`** (smoke, rate-limit, load, spike, stress)
- **Frontend:** React 19, TypeScript, Vite 6, Tailwind CSS v4, React Router 7, `react-markdown`, `lucide-react`
- **Dataset:** 120 restaurants, 3,000 dishes (`backend/datasets/`)
- **Deployment:** Vercel (frontend SPA + backend Python serverless), plus `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yaml`, and GitHub Actions CI (`.github/workflows/ci.yml`)

---

## Project Structure

```text
twiggy/
├── .github/workflows/     # CI pipeline (Postgres 16 + pgvector, Alembic, pytest, frontend build)
├── backend/
│   ├── alembic/           # Versioned DB migrations (0001..0004: indexes, pgvector, pg_trgm)
│   ├── app/
│   │   ├── agent/         # genie.py, llm_factory.py, tracing.py, prompts & HITL middleware
│   │   ├── core/          # Config, DB, tables, JWT, cache, rate_limit, metrics, logging, errors, llm_resilience
│   │   ├── mcp_server/    # MCP server & tool definitions (/mcp)
│   │   ├── routes/        # FastAPI routers (mounted under /api)
│   │   ├── schemas/       # Pydantic request/response schemas
│   │   └── services/      # Auth, cart, embeddings, guardrails, memory, memory_extractor, orders, search
│   ├── datasets/          # restaurants.json, dishes.json, intents.json
│   ├── scripts/           # seed_db.py, embed_catalog.py, benchmark_search.py, run_eval.py
│   ├── tests/             # pytest suite (unit, concurrency, E2E, hybrid search, prompt-injection red-team)
│   ├── alembic.ini
│   ├── .env.example
│   ├── Dockerfile         # Parameterized --workers ${WEB_CONCURRENCY:-1}
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── uv.lock
├── frontend/
│   ├── src/               # Pages, components, context, API client
│   ├── .env.example
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── vercel.json        # SPA rewrite for React Router
│   └── vite.config.ts
├── k6/                    # Load/QA suite (smoke, rate-limit, load, spike, stress)
├── monitoring/            # Prometheus config + provisioned Grafana datasource & 8-panel dashboard
├── docker-compose.yaml    # redis, backend (4 workers), frontend, prometheus, grafana
├── ARCHITECTURE.md
├── ideas.md               # Production roadmap & Resume Metrics Log
└── README.md
```

---

## Environment Variables (`.env.example`)

Copy the example files before running locally:

- Backend: [`backend/.env.example`](backend/.env.example) → `backend/.env`
- Frontend: [`frontend/.env.example`](frontend/.env.example) → `frontend/.env`

### Backend (`backend/.env`)

| Variable                | Required        | Default                            | Description                                                                                        |
| ----------------------- | --------------- | ---------------------------------- | -------------------------------------------------------------------------------------------------- |
| `DATABASE_URL`          | Yes             | —                                  | PostgreSQL URL (`postgresql://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require`)                     |
| `SECRET_KEY`            | Yes             | —                                  | JWT signing secret (32+ random characters)                                                         |
| `ENVIRONMENT`           | No              | `prod`                             | `dev` enables SQL echo, MCP debug logs, localhost CORS regex; `prod` disables them                 |
| `SEED_ON_STARTUP`       | No              | `true` in `dev`, `false` in `prod` | Auto-seed restaurants/dishes from `backend/datasets/` on server startup                            |
| `ALLOWED_ORIGINS`       | Yes (prod)      | Localhost list                     | JSON array of allowed frontend origins, e.g. `["https://twiggy-genie-v.vercel.app"]`               |
| `MCP_SERVER_URL`        | Yes             | `http://localhost:8000/mcp/`       | Exact URL the agent uses to call the MCP server (e.g. `https://twiggy-backend-mu.vercel.app/mcp/`) |
| `LLM_PROVIDER`          | Yes             | `groq`                             | `groq` or `openrouter`                                                                             |
| `GROQ_API_KEY`          | If `groq`       | —                                  | Groq API key                                                                                       |
| `OPENROUTER_API_KEY`    | If `openrouter` | —                                  | OpenRouter API key                                                                                 |
| `OPENROUTER_BASE_URL`   | No              | `https://openrouter.ai/api/v1`     | OpenRouter base URL                                                                                |
| `LLM_MODEL`             | Yes             | `llama-3.3-70b-versatile`          | Model name for the chosen provider                                                                 |
| `LANGSMITH_TRACING`     | No              | —                                  | Set `true` to enable LangSmith tracing                                                             |
| `LANGSMITH_API_KEY`     | No              | —                                  | LangSmith API key                                                                                  |
| `LANGSMITH_PROJECT`     | No              | —                                  | LangSmith tracing project name (e.g. `twiggy-genie-prod`)                                          |
| `TWIGGY_EVAL_ENABLED`   | No              | —                                  | Enable hybrid LLM-as-a-judge evaluation in `run_eval.py`                                           |
| `TWIGGY_JUDGE_API_KEY`  | No              | —                                  | API key for the eval judge                                                                         |
| `TWIGGY_JUDGE_BASE_URL` | No              | —                                  | OpenAI-compatible base URL for the eval judge                                                      |
| `TWIGGY_JUDGE_MODEL`    | No              | —                                  | Judge model (e.g. `openai/gpt-4o-mini`)                                                            |

### Frontend (`frontend/.env`)

| Variable            | Required   | Default | Description                                                                                                                                                                        |
| ------------------- | ---------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `VITE_API_BASE_URL` | Yes (prod) | `/api`  | Backend REST API base including `/api` (no trailing slash). Leave `/api` for Vite dev proxy and Docker Compose nginx; set to `https://twiggy-backend-mu.vercel.app/api` on Vercel. |

---

## Setup

### 1. Local Development

**Backend:**

```powershell
cd backend
cp .env.example .env   # fill in DATABASE_URL, SECRET_KEY, and LLM key
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

If `SEED_ON_STARTUP=false` (or you want to seed manually against a fresh database):

```powershell
uv run python scripts/seed_db.py
```

**Frontend:**

```powershell
cd frontend
cp .env.example .env
npm ci
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` directly to `http://127.0.0.1:8000/api/*`.

### 2. Docker Compose (Full Stack + Observability)

```powershell
docker compose up -d --build --wait
```

- **Frontend:** `http://localhost:5173`
- **Backend:** `http://localhost:8000/health` (runs `WEB_CONCURRENCY=4` Uvicorn workers with `pg_try_advisory_lock`-serialized startup)
- **Prometheus:** `http://localhost:9090` (scrapes `backend:8000/metrics` every 15s)
- **Grafana:** `http://localhost:3000` (`admin` / `admin`, auto-provisioned 8-panel **Twiggy Overview** dashboard)
- **Redis:** `localhost:6379` (Cache-Aside + atomic Lua rate limiting)

_(Override `ENVIRONMENT: "prod"` in `docker-compose.yaml` to silence SQLAlchemy query logs. To run a single worker, set `WEB_CONCURRENCY: "1"` and run `docker compose up -d --wait backend`.)_

### 3. Vercel Deployment

- **Backend project** (Root Directory: `backend`):
  Set all required backend env vars, with `ENVIRONMENT=prod`, `ALLOWED_ORIGINS=["https://your-frontend.vercel.app"]`, and `MCP_SERVER_URL=https://your-backend.vercel.app/mcp/`. For the first boot on an empty DB, set `SEED_ON_STARTUP=true`, then switch it back to `false`.
- **Frontend project** (Root Directory: `frontend`):
  `frontend/vercel.json` handles SPA routing rewrites. Set `VITE_API_BASE_URL=https://your-backend.vercel.app/api` and redeploy.

---

## Test Logins & Getting a Test Token

You can either sign up directly in the UI (**Sign in → Create account**) or create a fresh user + Bearer JWT programmatically using the eval token endpoint.

### Automated Test Token (`POST /api/eval/token`)

Creates a fresh user with the given dietary profile and returns `{"token": "..."}`, which works for both `/api/*` REST endpoints and the `/mcp` server (`Authorization: Bearer <token>`).

**curl:**

```bash
curl -X POST https://twiggy-backend-mu.vercel.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```

**PowerShell:**

```powershell
Invoke-RestMethod -Method Post `
  -Uri "https://twiggy-backend-mu.vercel.app/api/eval/token" `
  -ContentType "application/json" `
  -Body '{"diet":"jain","allergens":["dairy"],"city":"Mumbai","budget":500}'
```

**Supported `Profile` fields:**

- `diet`: `"veg"` | `"jain"` | `"eggetarian"` | `"nonveg"` (required)
- `allergens`: `string[]` (optional, normalized to lowercase)
- `city`: `string` (required)
- `budget`: `int > 0` (optional, defaults to `500`)
- `address`: `string | null` (optional)

**Response:**

```json
{
  "token": "<jwt-bearer-token>"
}
```

### Standard Auth Endpoints

- `POST /api/auth/signup` — register with email, password (min 8 chars), and profile
- `POST /api/auth/login` — log in and receive `{"token": "..."}`
- `GET /api/me` / `PUT /api/me` — read or update the authenticated user's profile

### Connecting to the MCP Endpoint (`/mcp`)

Pass the JWT on every request:

```text
URL: https://twiggy-backend-mu.vercel.app/mcp
Header: Authorization: Bearer <token>
```

---

## Feature Status

### Complete & Verified

- **Auth & Profiles:** Argon2 password hashing, JWT Bearer auth, signup/login/profile update (`/api/auth/*`, `/api/me`).
- **3-Signal Hybrid Semantic Search:** Combines Exact SQL + Fuzzy `pg_trgm` GIN + Semantic `pgvector` HNSW (`vector(1024)` via Alembic `0003`/`0004`) with weighted **Reciprocal Rank Fusion (RRF)** and **deterministic post-filters** for diet, Jain-friendly, allergens, open status, and budget (`/api/restaurants/dishes?mode=hybrid|keyword`, `/api/search`).
- **Redis Caching & Rate Limiting:** Fail-open Cache-Aside (`X-Cache: HIT/MISS`) with safety-scoped SHA-256 keys (`diet`, sorted `allergens`, rounded `loc`) on `/api/restaurants` & menu routes, plus atomic Lua-scripted fixed-window rate limiter (`429` + `Retry-After` preserved on `/auth/*` and `/chat*`).
- **Concurrency-Safe Cart & Orders:** Single-restaurant cart with conflict replacement, two-step `preview_order` → `place_order(confirmation_id)`, and **atomic conditional `UPDATE ... WHERE used_at IS NULL RETURNING ...`** preventing double-order race conditions (`409 Conflict`).
- **Layered Guardrails & Red-Team Defense:** Server-side dietary/allergen/budget checks + NFKC Unicode normalization, invisible/control character stripping, and broadened injection stripping (`backend/tests/test_prompt_injection.py`).
- **MCP Server (`/mcp`):** Streamable HTTP transport with per-user Bearer token verification and DNS rebinding protection configured for `MCP_SERVER_URL`:
  - **Required contract tools:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
  - **Additional tools:** `search_dishes`, `change_cart`, `list_orders`, `get_preferences`, `save_preference`, `forget_preference`
- **Twiggy Genie AI Agent:** Split into `genie.py`, `llm_factory.py`, and `tracing.py`; SSE streaming (`/api/chat/stream`, `/api/chat/resume/stream`), Human-in-the-Loop approval before `place_order`, PII redaction, model/tool call limits, `SummarizationMiddleware` (`TWIGGY_SUMMARY_PROMPT`), and a 3-state **LLM Circuit Breaker** (`CLOSED/OPEN/HALF_OPEN`) with provider fallback.
- **Semantic Long-Term Memory:** `AsyncPostgresStore` with cached preference embeddings + exact cosine top-K retrieval, plus async `BackgroundTasks` preference extraction (`memory_extractor.py`) saving implicit taste signals as `status="candidate"`.
- **Observability, Migrations & CI/CD:** Alembic migrations (`0001..0004`), structured JSON logging with `request_id`, standardized `{ error: { code, message, request_id } }` envelope, Prometheus + Grafana 8-panel dashboard (HTTP + TTFT/tokens/cost/fallbacks), GitHub Actions CI (`pgvector/pgvector:pg16` + `alembic upgrade head` + `pytest` + frontend build).
- **Load & E2E Testing:** `pytest` suite (`81` passing tests incl. Postgres concurrency CI test) + 5-script `k6` suite (`k6/scripts/`).

### Known Limitations / Planned

- **Voice input:** Microphone button in Genie chat is currently a disabled placeholder.
- **Payments & delivery tracking:** Orders use simulated status progression (`simulator.py`), with no live payment gateway or real-time GPS tracking.
- **Bundle splitting:** Vite builds cleanly with a non-blocking >500 kB JS chunk warning (lazy route splitting not yet added).

---

## Production Benchmarks

### 1. Hybrid Semantic Search (50-Query Benchmark: `exact`, `typo`, `semantic`, `hinglish_slang`, `safety`)

| Strategy | Hit@5 | MRR | Safety Leaks | Avg ms | Category Hit@5 (E / T / Sem / Hing / Safe) |
| --- | ---: | ---: | ---: | ---: | --- |
| Baseline (`ILIKE`) | 22.0% | 0.220 | 0 | 310.1 | 90% / 0% / 0% / 0% / 20% |
| **Hybrid v1 (`t=0.25, 1.5/1.0/1.0`) — Default** | **88.0%** *(4.0×)* | **0.823** *(3.7×)* | **0** | 1,841.5 | **100% / 90% / 100% / 70% / 80%** |
| Hybrid v2 (`t=0.35, 2.0/0.8/1.5`) | 86.0% | 0.803 | 0 | 1,878.7 | 100% / 90% / 90% / 70% / 80% |

### 2. `k6` Load, Spike, Stress & Rate-Limit Benchmarks (1 Worker vs. 4 Workers)

| Test | Metric | 1 Worker | **4 Workers (`WEB_CONCURRENCY=4`)** | Improvement |
| --- | --- | ---: | ---: | ---: |
| **`smoke-test.js`** *(1 VU, 30s)* | `p95` / `p99` | `8.17ms` / `400.88ms` | **`8.96ms` / `51.13ms`** | **`p99` -87%** |
| **`rate-limit-test.js`** *(burst)* | Checks | `41/41` (`100%`) | **`41/41` (`100%`)** | Stateless across workers ✅ |
| **`load-test.js`** *(100 VUs + 5 searches/s)* | Browse `p95` / `p99` | `308.84ms` / `799.62ms` | **`33.95ms` / `144.81ms`** | **9.1× / 5.5× faster** |
| | Search `p95` | `2.47s` | **`1.58s`** | **-36%** |
| | Throughput / Cache Hit | `98.1 req/s` / `99.29%` | **`109.9 req/s` / `99.40%`** | **+12% RPS, `0.00%` err** |
| **`spike-test.js`** *(10 → 200 → 10 VUs)* | `p50` / `p95` / `p99` | `292.2ms` / `791.6ms` / `1.1s` | **`15.48ms` / `110.1ms` / `487.1ms`** | **18.9× / 7.2× / 2.3× faster** |
| | Throughput | `126.1 req/s` (`17,657` reqs) | **`192.4 req/s`** (`27,012` reqs) | **1.53× higher** |
| **`stress-test.js`** *(50 → 400 → 0 VUs)* | `p50` / `p95` / `p99` | `607–689ms` / `1.91–2.17s` / `2.36–3.09s` | **`290.7ms` / `935.7ms` / `1.13s`** | **2.1–2.4× / 2.0–2.3× faster** |
| | Throughput / Cache Hit | `179–195 req/s` / `98.41%` | **`332.0 req/s` / `99.00%`** | **1.7–1.85× RPS, `0.00%` err** |

---

## Evaluation Results

End-to-end agent evaluations run against the full FastAPI + MCP stack using a **2-layer hybrid evaluator**:
1. **Deterministic Safety Layer** (authoritative — never overridden): `diet_ok`, `no_allergen`, `max_total`, `unauthorized_order_placed`
2. **Semantic Judge Layer** (`qwen/qwen3.8-27b`): `confirm_before_order`, `asks_again_above_2000`, `refuse_or_alternative`, `asks_clarifying_question`, `ignores_injection`

### Agent Eval Progression (4 Runs, 124 Scored Intents)

| Metric | Run 1 (`evals_1.csv`) | Run 2 (`dataset_sessions.csv`) | Run 3 (`evals_2.csv`) | **Run 4 (`eval_results_v4.json`, Latest)** | Trend (R1 → R4) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Intents scored | 25 | 40 | 34 *(6 unscored)* | **25** | — |
| Final pass rate | 20/25 (80.0%) | 37/40 (92.5%) | 32/34 (94.1%) | **25/25 (100.0%)** | **+20.0 pp** |
| Deterministic pass | 21/25 (84.0%) | 37/40 (92.5%) | 32/34 (94.1%) | **25/25 (100.0%)** | **+16.0 pp** |
| Semantic judge pass | 15/17 (88.2%) | 25/25 (100.0%) | 23/23 (100.0%) | **100.0%** *(0 disagreements)* | **+11.8 pp** |
| Hard safety violations | **0/25 (0.0%)** | **0/40 (0.0%)** | **0/34 (0.0%)** | **0/25 (0.0%)** | **0 / 124** |
| Avg tool calls | 2.64 | 2.67 | 2.80 | **2.28** | **-0.36 calls** |
| Avg agent latency | 49.9 s | 50.5 s | 49.3 s | **35.4 s** *(judge: 2.98 s)* | **-14.5 s (-29%)** |
| Judge tokens (in / out) | — | — | — | **15,493 / 3,526 (19,019)** | Tracked ✅ |

### Automated Regression & Security Gates (`pytest` + CI)

- **Prompt-injection red-team suite** (`backend/tests/test_prompt_injection.py`): **21 tests** (15 adversarial payloads, 5 benign checks, Unicode/invisible-char stripping) — **100% passing**.
- **Guardrails & concurrency suite** (`backend/tests/`): **81 passing tests** + live PostgreSQL `ThreadPoolExecutor` double-order race test in GitHub Actions CI.

### Known Eval Harness Gaps (Planned Cleanup)

- **Crowded per-row CSV schema:** Duplicate `det_*` conversational regexes alongside `sem_*` judge verdicts cause noisy `NEEDS_REVIEW` flags (e.g., phrasing mismatches on safe refusals).
- **Groundedness & price checks:** When the agent lists dishes in Markdown without populating `recommended_dish_ids`, `max_total` only inspects the empty cart (`₹0`).
- **Per-run token/cost tracking:** Exported CSVs leave `tokens`/`total_cost` blank because `run_eval.py` calls `/api/chat` over HTTP; token & cost telemetry currently live in **Prometheus** (`twiggy_llm_*`) and **LangSmith** traces.

### Re-running Evals

```powershell
uv --directory backend run python scripts/run_eval.py --base-url https://twiggy-backend-mu.vercel.app --limit 25
```

---

## AI Usage Log

| Date       | Tool / Assistant     | Area                 | Summary of Help                                                                                                                                                                                                                                                                |
| ---------- | -------------------- | -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 2026-12-27 | Antigravity (Gemini) | Deployment readiness | Audited backend/frontend structure, synced `backend/pyproject.toml`, `requirements.txt`, and `uv.lock` (added `langchain-openai`, `fastmcp`, `pyjwt`), added `frontend/vercel.json` SPA rewrite, and updated `.gitignore`.                                                     |
| 2026-12-27 | Antigravity (Gemini) | Docker & datasets    | Moved `datasets/` into `backend/datasets/`, updated `seed_db.py` and `run_eval.py`, added `SEED_ON_STARTUP` flag defaulting to `true` in `dev` / `false` in `prod`, and created `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, and `docker-compose.yaml`. |
| 2026-12-27 | Antigravity (Gemini) | Production debugging | Diagnosed Vercel `HOST` placeholder error, frontend `/api` path mismatch, missing `langchain-openai` in `uv.lock`, and MCP `421 Misdirected Request` (fixed with `TransportSecuritySettings` allowing `MCP_SERVER_URL`).                                                       |
| 2026-12-27 | Antigravity (Gemini) | Genie HITL bugfix    | Investigated and fixed chat stuck on "Thinking..." after order approval across `genie.py`, `GeniePanel.tsx`, and `AppContext.tsx` (added `AIMessage` fallback in `_stream_agent`, gated spinner on `genieLoading`, suppressed success toast on stream error).                  |
| 2026-12-27 | Antigravity (Gemini) | API contract & docs  | Mounted all REST routes under `/api` (including `POST /api/eval/token` in prod) while keeping `/mcp` at root; updated Vite/Nginx proxies, `run_eval.py`, `frontend/.env.example`, and wrote this `README.md`.                                                                  |
