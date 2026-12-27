# Twiggy Genie

A full-stack food discovery and ordering platform with an AI assistant (**Twiggy Genie**) powered by FastAPI, MCP (Model Context Protocol), LangChain/LangGraph, PostgreSQL, and React + Vite.

- **Live Frontend:** `https://twiggy-genie-v.vercel.app`
- **Live Backend:** `https://twiggy-backend-mu.vercel.app`
- **REST API base:** `/api` (health also available at `/health`)
- **MCP Endpoint:** `/mcp` (Streamable HTTP, Bearer JWT auth per user)

---

## Tech Stack

- **Backend:** Python 3.13, FastAPI, SQLModel / SQLAlchemy, PostgreSQL (`psycopg`), Argon2 + PyJWT, MCP (`mcp` + `fastmcp`), LangChain (`langchain[mcp]`, `langchain-groq`, `langchain-openai`), LangGraph (`AsyncPostgresSaver`, `AsyncPostgresStore`)
- **Frontend:** React 19, TypeScript, Vite 6, Tailwind CSS v4, React Router 7, `react-markdown`, `lucide-react`
- **Dataset:** 120 restaurants, 3,000 dishes (`backend/datasets/`)
- **Deployment:** Vercel (frontend SPA + backend Python serverless), plus `backend/Dockerfile`, `frontend/Dockerfile`, and `docker-compose.yaml`

---

## Project Structure

```text
twiggy/
├── backend/
│   ├── app/
│   │   ├── agent/         # Genie agent, prompts, streaming & HITL approval
│   │   ├── core/          # Config, DB engine, SQLModel tables, JWT security
│   │   ├── mcp_server/    # MCP server & tool definitions (/mcp)
│   │   ├── routes/        # FastAPI routers (mounted under /api)
│   │   ├── schemas/       # Pydantic request/response schemas
│   │   └── services/      # Auth, cart, guardrails, memory, orders, search
│   ├── datasets/          # restaurants.json, dishes.json, intents.json
│   ├── scripts/           # seed_db.py, run_eval.py, semantic_evaluator.py
│   ├── .env.example
│   ├── Dockerfile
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
├── docker-compose.yaml
└── README.md
```

---

## Environment Variables (`.env.example`)

Copy the example files before running locally:

- Backend: [`backend/.env.example`](backend/.env.example) → `backend/.env`
- Frontend: [`frontend/.env.example`](frontend/.env.example) → `frontend/.env`

### Backend (`backend/.env`)

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `DATABASE_URL` | Yes | — | PostgreSQL URL (`postgresql://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require`) |
| `SECRET_KEY` | Yes | — | JWT signing secret (32+ random characters) |
| `ENVIRONMENT` | No | `prod` | `dev` enables SQL echo, MCP debug logs, localhost CORS regex; `prod` disables them |
| `SEED_ON_STARTUP` | No | `true` in `dev`, `false` in `prod` | Auto-seed restaurants/dishes from `backend/datasets/` on server startup |
| `ALLOWED_ORIGINS` | Yes (prod) | Localhost list | JSON array of allowed frontend origins, e.g. `["https://twiggy-genie-v.vercel.app"]` |
| `MCP_SERVER_URL` | Yes | `http://localhost:8000/mcp/` | Exact URL the agent uses to call the MCP server (e.g. `https://twiggy-backend-mu.vercel.app/mcp/`) |
| `LLM_PROVIDER` | Yes | `groq` | `groq` or `openrouter` |
| `GROQ_API_KEY` | If `groq` | — | Groq API key |
| `OPENROUTER_API_KEY` | If `openrouter` | — | OpenRouter API key |
| `OPENROUTER_BASE_URL` | No | `https://openrouter.ai/api/v1` | OpenRouter base URL |
| `LLM_MODEL` | Yes | `llama-3.3-70b-versatile` | Model name for the chosen provider |
| `LANGSMITH_TRACING` | No | — | Set `true` to enable LangSmith tracing |
| `LANGSMITH_API_KEY` | No | — | LangSmith API key |
| `LANGSMITH_PROJECT` | No | — | LangSmith tracing project name (e.g. `twiggy-genie-prod`) |
| `TWIGGY_EVAL_ENABLED` | No | — | Enable hybrid LLM-as-a-judge evaluation in `run_eval.py` |
| `TWIGGY_JUDGE_API_KEY` | No | — | API key for the eval judge |
| `TWIGGY_JUDGE_BASE_URL` | No | — | OpenAI-compatible base URL for the eval judge |
| `TWIGGY_JUDGE_MODEL` | No | — | Judge model (e.g. `openai/gpt-4o-mini`) |

### Frontend (`frontend/.env`)

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `VITE_API_BASE_URL` | Yes (prod) | `/api` | Backend REST API base including `/api` (no trailing slash). Leave `/api` for Vite dev proxy and Docker Compose nginx; set to `https://twiggy-backend-mu.vercel.app/api` on Vercel. |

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

### 2. Docker Compose

```powershell
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend: `http://localhost:8000/health`

*(Override `ENVIRONMENT: "prod"` in `docker-compose.yaml` to silence SQLAlchemy query logs.)*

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
- **Discovery & Search:** Restaurant listing, dish search, unified search, and menu retrieval with diet, Jain-friendly, allergen, open-only, price, and sort filters.
- **Cart & Orders:** Single-restaurant cart management with conflict replacement prompt, order preview returning a `confirmation_id`, order placement requiring that `confirmation_id`, order listing, tracking, and cancellation.
- **Guardrails:** Server-side dietary/allergen safety checks and order total cap enforcement.
- **MCP Server (`/mcp`):** Streamable HTTP transport with per-user Bearer token verification and DNS rebinding protection configured for `MCP_SERVER_URL`:
  - **Required contract tools:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
  - **Additional tools:** `search_dishes`, `change_cart`, `list_orders`, `get_preferences`, `save_preference`, `forget_preference`
- **Twiggy Genie AI Agent:** LangChain + MCPAdapter agent with SSE streaming (`/api/chat/stream`, `/api/chat/resume/stream`), Human-in-the-Loop approval before `place_order`, PII redaction middleware, model/tool call limits, and persistent chat threads.
- **Cross-Thread Memory:** LangGraph `AsyncPostgresStore` for explicit user taste preferences + order history taste signals (`/api/me/memories`).
- **Eval Suite:** `backend/scripts/run_eval.py` with LangSmith integration and optional hybrid semantic LLM-as-a-judge evaluation.
- **Deployment Configs:** Synced `pyproject.toml`, `requirements.txt`, and `uv.lock`; `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `docker-compose.yaml`, and `frontend/vercel.json`.

### Known Limitations / Planned
- **Voice input:** Microphone button in Genie chat is currently a disabled placeholder.
- **Payments & delivery tracking:** Orders use simulated status progression (`simulator.py`), with no live payment gateway or real-time GPS tracking.
- **Bundle splitting:** Vite builds cleanly with a non-blocking >500 kB JS chunk warning (lazy route splitting not yet added).

---

## AI Usage Log

| Date | Tool / Assistant | Area | Summary of Help |
| --- | --- | --- | --- |
| 2026-12-27 | Antigravity (Gemini) | Deployment readiness | Audited backend/frontend structure, synced `backend/pyproject.toml`, `requirements.txt`, and `uv.lock` (added `langchain-openai`, `fastmcp`, `pyjwt`), added `frontend/vercel.json` SPA rewrite, and updated `.gitignore`. |
| 2026-12-27 | Antigravity (Gemini) | Docker & datasets | Moved `datasets/` into `backend/datasets/`, updated `seed_db.py` and `run_eval.py`, added `SEED_ON_STARTUP` flag defaulting to `true` in `dev` / `false` in `prod`, and created `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, and `docker-compose.yaml`. |
| 2026-12-27 | Antigravity (Gemini) | Production debugging | Diagnosed Vercel `HOST` placeholder error, frontend `/api` path mismatch, missing `langchain-openai` in `uv.lock`, and MCP `421 Misdirected Request` (fixed with `TransportSecuritySettings` allowing `MCP_SERVER_URL`). |
| 2026-12-27 | Antigravity (Gemini) | Genie HITL bugfix | Investigated and fixed chat stuck on "Thinking..." after order approval across `genie.py`, `GeniePanel.tsx`, and `AppContext.tsx` (added `AIMessage` fallback in `_stream_agent`, gated spinner on `genieLoading`, suppressed success toast on stream error). |
| 2026-12-27 | Antigravity (Gemini) | API contract & docs | Mounted all REST routes under `/api` (including `POST /api/eval/token` in prod) while keeping `/mcp` at root; updated Vite/Nginx proxies, `run_eval.py`, `frontend/.env.example`, and wrote this `README.md`. |
