# Twiggy Genie — k6 Load & Rate-Limit Test Suite

Four performance/QA scripts following k6 best practices (thresholds, realistic think times, custom metrics, and response `check()`s):

| Script | Purpose | Key Thresholds |
| --- | --- | --- |
| `scripts/smoke-test.js` | 1-VU sanity check on `/health`, `/api/restaurants`, `/metrics` | `p(95)<500ms`, `failed<1%` |
| `scripts/load-test.js` | Production load test: `100` browse VUs + `5` hybrid searches/sec | browse `p(95)<300ms`, cache hit `>70%`, search `p(95)<2500ms` |
| `scripts/rate-limit-test.js` | End-to-end `/api/auth/login` rate-limit verification (`10` allowed → `429` + `Retry-After` + pure error envelope, clean IP unaffected) | `checks==100%`, `allowed==10`, `blocked==3` |
| `scripts/spike-test.js` | Sudden dinner-rush surge `10 → 200 → 10` VUs verifying recovery | `p(95)<1000ms`, `failed<5%` |
| `scripts/stress-test.js` | Breaking-point ramp `50 → 100 → 200 → 300 → 400 → 0` VUs (80% cached / 20% Postgres miss) | `p(95)<1500ms`, `p(99)<3000ms`, `failed<5%` |

## Running Locally (Zero Install Needed with Docker!)

If `k6` is **not** installed natively, run it via the official `grafana/k6` image against your Docker Compose backend:

```powershell
# Smoke test
docker run --rm -i --network twiggy_default grafana/k6 run -e BASE_URL=http://backend:8000 - < k6/scripts/smoke-test.js

# Rate-limit E2E verification (watch Grafana's 429 panel light up!)
docker run --rm -i --network twiggy_default grafana/k6 run -e BASE_URL=http://backend:8000 - < k6/scripts/rate-limit-test.js

# Load test (watch Cache Hit Ratio + p95/p99 latency in Grafana at http://localhost:3000!)
docker run --rm -i --network twiggy_default grafana/k6 run -e BASE_URL=http://backend:8000 - < k6/scripts/load-test.js

# Spike test
docker run --rm -i --network twiggy_default grafana/k6 run -e BASE_URL=http://backend:8000 - < k6/scripts/spike-test.js
```

> **Tip:** Open Grafana at `http://localhost:3000` side-by-side while running `load-test.js` or `spike-test.js` to watch RPS, p50/p95/p99 latency, cache hit ratio, and `429` blocks update live!
