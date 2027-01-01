import {
  Activity,
  Cpu,
  Database,
  Gauge,
  Pause,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, type TelemetrySummary } from "../lib/api";

function KpiCard({
  label,
  value,
  sub,
  icon: Icon,
  tone = "neutral",
}: {
  label: string;
  value: string;
  sub: string;
  icon: typeof Activity;
  tone?: "neutral" | "safe" | "accent";
}) {
  const toneClass =
    tone === "safe"
      ? "text-[var(--safe)]"
      : tone === "accent"
        ? "text-[var(--accent)]"
        : "text-[var(--ink)]";

  return (
    <div className="rounded-2xl border border-[var(--border)] bg-white p-5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm-ui font-medium text-[var(--ink-muted)]">
          {label}
        </span>
        <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[var(--surface)]">
          <Icon className={`h-4 w-4 ${toneClass}`} />
        </span>
      </div>
      <div className={`tabular mt-3 text-3xl font-semibold tracking-tight ${toneClass}`}>
        {value}
      </div>
      <p className="mt-1 text-xs text-[var(--ink-muted)]">{sub}</p>
    </div>
  );
}

function MeterBar({
  label,
  value,
  max,
  display,
  color = "bg-[var(--ink)]",
}: {
  label: string;
  value: number;
  max: number;
  display: string;
  color?: string;
}) {
  const pct = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0;
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="font-medium text-[var(--ink)]">{label}</span>
        <span className="tabular text-[var(--ink-muted)]">{display}</span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface)]">
        <div
          className={`h-full rounded-full transition-all duration-500 ${color}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

export function TelemetryPage() {
  const [data, setData] = useState<TelemetrySummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [live, setLive] = useState(true);
  const [lastUpdated, setLastUpdated] = useState<string>("");

  const load = useCallback(async () => {
    try {
      const summary = await api.getTelemetrySummary();
      setData(summary);
      setError(null);
      setLastUpdated(new Date().toLocaleTimeString());
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load telemetry summary.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!live) return;
    const timer = window.setInterval(() => {
      void load();
    }, 5000);
    return () => window.clearInterval(timer);
  }, [live, load]);

  if (loading && !data) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div className="animate-pulse space-y-6">
          <div className="h-8 w-64 rounded-lg bg-[var(--surface)]" />
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="h-32 rounded-2xl bg-[var(--surface)]" />
            ))}
          </div>
        </div>
      </main>
    );
  }

  const maxHttpLatency = Math.max(
    data?.http.p99_ms ?? 0,
    data?.http.p95_ms ?? 0,
    100,
  );
  const totalCacheOps = (data?.cache.hits ?? 0) + (data?.cache.misses ?? 0);
  const totalTokens = data?.llm.total_tokens ?? 0;

  return (
    <main className="mx-auto max-w-6xl space-y-8 px-4 py-8 sm:px-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-2 rounded-full bg-[var(--surface)] px-3 py-1 text-xs font-medium text-[var(--ink-muted)]">
            <span
              className={`h-2 w-2 rounded-full ${
                live ? "bg-[var(--safe)] animate-pulse" : "bg-[var(--ink-muted)]"
              }`}
            />
            {live ? "Live polling · 5s" : "Paused"}
            {lastUpdated ? ` · Updated ${lastUpdated}` : ""}
          </div>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight text-[var(--ink)]">
            AI & System Telemetry
          </h1>
          <p className="mt-1 text-body text-[var(--ink-muted)]">
            Live backend latency, Redis cache efficiency, LLM token cost, and
            verified guardrail/eval history.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setLive((v) => !v)}
            className="surface-transition inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-white px-3.5 py-2 text-sm-ui font-medium text-[var(--ink)] hover:bg-[var(--surface)]"
          >
            {live ? (
              <>
                <Pause className="h-3.5 w-3.5" /> Pause
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" /> Resume
              </>
            )}
          </button>
          <button
            type="button"
            onClick={() => void load()}
            className="surface-transition inline-flex items-center gap-1.5 rounded-full bg-[var(--ink)] px-3.5 py-2 text-sm-ui font-medium text-white hover:bg-[#223831]"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm-ui text-red-700">
          {error}
        </div>
      )}

      {data && (
        <>
          {data.workers_configured > 1 && (
            <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)]/70 px-4 py-2.5 text-xs text-[var(--ink-muted)]">
              Running with{" "}
              <strong className="text-[var(--ink)]">
                WEB_CONCURRENCY={data.workers_configured}
              </strong>
              . Live counters reflect the worker handling each poll; Prometheus
              / Grafana aggregate continuous scrapes.
            </div>
          )}

          {/* Top KPI Row */}
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Total Requests"
              value={data.http.total_requests.toLocaleString()}
              sub={`5xx error rate: ${data.http.error_rate_pct.toFixed(2)}%`}
              icon={Activity}
            />
            <KpiCard
              label="HTTP p95 Latency"
              value={`${data.http.p95_ms.toFixed(1)} ms`}
              sub={`p50 ${data.http.p50_ms.toFixed(1)} ms · p99 ${data.http.p99_ms.toFixed(1)} ms`}
              icon={Gauge}
              tone={data.http.p95_ms <= 300 ? "safe" : "accent"}
            />
            <KpiCard
              label="Redis Cache Hit %"
              value={`${data.cache.hit_rate_pct.toFixed(1)}%`}
              sub={`${data.cache.hits.toLocaleString()} hits · ${data.cache.misses.toLocaleString()} misses`}
              icon={Database}
              tone="safe"
            />
            <KpiCard
              label="LLM Cost (USD)"
              value={`$${data.llm.cost_usd.toFixed(4)}`}
              sub={`${totalTokens.toLocaleString()} tokens · ${data.llm.fallbacks_total} fallbacks`}
              icon={Sparkles}
              tone="accent"
            />
          </section>

          {/* Live Backend & AI Telemetry */}
          <section className="grid gap-6 lg:grid-cols-2">
            {/* Backend Latency, Cache & Rate Limit */}
            <div className="space-y-6 rounded-2xl border border-[var(--border)] bg-white p-6">
              <div className="flex items-center gap-2">
                <Zap className="h-4 w-4 text-[var(--accent)]" />
                <h2 className="text-lg font-semibold text-[var(--ink)]">
                  Backend Latency & Protection
                </h2>
              </div>

              <div className="space-y-3">
                <MeterBar
                  label="p50 (median)"
                  value={data.http.p50_ms}
                  max={maxHttpLatency}
                  display={`${data.http.p50_ms.toFixed(1)} ms`}
                  color="bg-[var(--safe)]"
                />
                <MeterBar
                  label="p95 (tail)"
                  value={data.http.p95_ms}
                  max={maxHttpLatency}
                  display={`${data.http.p95_ms.toFixed(1)} ms`}
                  color="bg-[var(--ink)]"
                />
                <MeterBar
                  label="p99 (worst 1%)"
                  value={data.http.p99_ms}
                  max={maxHttpLatency}
                  display={`${data.http.p99_ms.toFixed(1)} ms`}
                  color="bg-[var(--accent)]"
                />
              </div>

              <div className="border-t border-[var(--border)] pt-4 space-y-3">
                <div className="flex items-center justify-between text-sm-ui">
                  <span className="font-medium text-[var(--ink)]">
                    Cache Lookups
                  </span>
                  <span className="tabular text-xs text-[var(--ink-muted)]">
                    {totalCacheOps.toLocaleString()} total
                  </span>
                </div>
                <MeterBar
                  label="Hits"
                  value={data.cache.hits}
                  max={Math.max(totalCacheOps, 1)}
                  display={`${data.cache.hits.toLocaleString()} (${data.cache.hit_rate_pct.toFixed(1)}%)`}
                  color="bg-[var(--safe)]"
                />
                <div className="flex items-center justify-between rounded-xl bg-[var(--surface)]/70 px-3.5 py-2.5 text-sm-ui">
                  <span className="text-[var(--ink-muted)]">
                    Rate-limited requests (HTTP 429)
                  </span>
                  <span className="tabular font-semibold text-[var(--ink)]">
                    {data.rate_limit.blocked_total}
                  </span>
                </div>
              </div>
            </div>

            {/* AI / LLM Telemetry */}
            <div className="space-y-6 rounded-2xl border border-[var(--border)] bg-white p-6">
              <div className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-[var(--accent)]" />
                <h2 className="text-lg font-semibold text-[var(--ink)]">
                  Applied AI & LLM Telemetry
                </h2>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-xl bg-[var(--surface)]/70 p-3.5">
                  <div className="text-xs text-[var(--ink-muted)]">TTFT p50</div>
                  <div className="tabular mt-1 text-xl font-semibold text-[var(--ink)]">
                    {data.llm.ttft_p50_ms.toFixed(0)} ms
                  </div>
                </div>
                <div className="rounded-xl bg-[var(--surface)]/70 p-3.5">
                  <div className="text-xs text-[var(--ink-muted)]">TTFT p95</div>
                  <div className="tabular mt-1 text-xl font-semibold text-[var(--ink)]">
                    {data.llm.ttft_p95_ms.toFixed(0)} ms
                  </div>
                </div>
              </div>

              <div className="space-y-3">
                <MeterBar
                  label="Prompt tokens"
                  value={data.llm.prompt_tokens}
                  max={Math.max(totalTokens, 1)}
                  display={data.llm.prompt_tokens.toLocaleString()}
                  color="bg-[var(--ink)]"
                />
                <MeterBar
                  label="Completion tokens"
                  value={data.llm.completion_tokens}
                  max={Math.max(totalTokens, 1)}
                  display={data.llm.completion_tokens.toLocaleString()}
                  color="bg-[var(--accent)]"
                />
              </div>

              <div className="border-t border-[var(--border)] pt-4 space-y-2">
                <div className="flex items-center justify-between text-sm-ui">
                  <span className="text-[var(--ink-muted)]">
                    Circuit-breaker fallbacks
                  </span>
                  <span className="tabular font-semibold text-[var(--ink)]">
                    {data.llm.fallbacks_total}
                  </span>
                </div>
                <div className="flex items-center justify-between text-sm-ui">
                  <span className="text-[var(--ink-muted)]">
                    Red-team injection tests
                  </span>
                  <span className="tabular font-semibold text-[var(--safe)]">
                    {data.benchmarks.prompt_injection_tests.passed}/
                    {data.benchmarks.prompt_injection_tests.total} passing
                  </span>
                </div>
                <div className="flex items-center justify-between text-sm-ui">
                  <span className="text-[var(--ink-muted)]">
                    Backend pytest suite
                  </span>
                  <span className="tabular font-semibold text-[var(--safe)]">
                    {data.benchmarks.backend_pytest_tests} passing
                  </span>
                </div>
              </div>
            </div>
          </section>

          {/* Top Routes */}
          <section className="rounded-2xl border border-[var(--border)] bg-white p-6">
            <h2 className="text-lg font-semibold text-[var(--ink)]">
              Top Routes (Current Worker)
            </h2>
            {data.http.top_routes.length === 0 ? (
              <p className="mt-3 text-sm-ui text-[var(--ink-muted)]">
                No HTTP traffic recorded yet on this worker. Browse Discover or
                chat with Genie to see live routes appear.
              </p>
            ) : (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-sm-ui">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-xs uppercase tracking-wider text-[var(--ink-muted)]">
                      <th className="pb-2 pr-4">Method</th>
                      <th className="pb-2 pr-4">Route Template</th>
                      <th className="pb-2 pr-4 text-right">Requests</th>
                      <th className="pb-2 text-right">Errors (5xx/429)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.http.top_routes.map((route) => (
                      <tr
                        key={`${route.method}-${route.path}`}
                        className="border-b border-[var(--border)]/60 last:border-0"
                      >
                        <td className="py-2.5 pr-4 font-mono text-xs font-semibold text-[var(--ink)]">
                          {route.method}
                        </td>
                        <td className="py-2.5 pr-4 font-mono text-xs text-[var(--ink-muted)]">
                          {route.path}
                        </td>
                        <td className="tabular py-2.5 pr-4 text-right font-medium text-[var(--ink)]">
                          {route.requests.toLocaleString()}
                        </td>
                        <td className="tabular py-2.5 text-right text-[var(--ink-muted)]">
                          {route.errors}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Verified Eval & Hybrid Search Benchmarks */}
          <section className="grid gap-6 lg:grid-cols-2">
            {/* Agent Eval Progression */}
            <div className="rounded-2xl border border-[var(--border)] bg-white p-6">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-[var(--safe)]" />
                  <h2 className="text-lg font-semibold text-[var(--ink)]">
                    Agent Eval Progression
                  </h2>
                </div>
                <span className="rounded-full bg-[var(--surface)] px-2.5 py-0.5 text-xs font-medium text-[var(--safe)]">
                  0 / 124 safety leaks
                </span>
              </div>
              <p className="mt-1 text-xs text-[var(--ink-muted)]">
                Hybrid deterministic safety + LLM semantic judge (Run 1 → Run 4)
              </p>

              <div className="mt-5 space-y-3.5">
                {data.benchmarks.eval_runs.map((run) => (
                  <MeterBar
                    key={run.run}
                    label={`${run.run} (${run.intents} intents · avg ${run.avg_latency_s}s)`}
                    value={run.final_pass_pct}
                    max={100}
                    display={`${run.final_pass_pct.toFixed(1)}%`}
                    color={
                      run.final_pass_pct === 100
                        ? "bg-[var(--safe)]"
                        : "bg-[var(--ink)]"
                    }
                  />
                ))}
              </div>
            </div>

            {/* Hybrid Search Benchmark */}
            <div className="rounded-2xl border border-[var(--border)] bg-white p-6">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-lg font-semibold text-[var(--ink)]">
                  Hybrid Search (50 Queries)
                </h2>
                <span className="rounded-full bg-[var(--surface)] px-2.5 py-0.5 text-xs font-medium text-[var(--safe)]">
                  Hit@5 {data.benchmarks.search.baseline_hit_at_5}% →{" "}
                  {data.benchmarks.search.hybrid_hit_at_5}% (4.0×)
                </span>
              </div>
              <p className="mt-1 text-xs text-[var(--ink-muted)]">
                MRR {data.benchmarks.search.baseline_mrr.toFixed(3)} →{" "}
                {data.benchmarks.search.hybrid_mrr.toFixed(3)} ·{" "}
                {data.benchmarks.search.safety_leaks} safety leaks
              </p>

              <div className="mt-5 space-y-3.5">
                {data.benchmarks.search.categories.map((cat) => (
                  <div key={cat.name} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-[var(--ink)]">
                        {cat.name}
                      </span>
                      <span className="tabular text-[var(--ink-muted)]">
                        ILIKE {cat.baseline}% → Hybrid{" "}
                        <strong className="text-[var(--safe)]">
                          {cat.hybrid}%
                        </strong>
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface)]">
                      <div
                        className="h-full rounded-full bg-[var(--safe)]"
                        style={{ width: `${cat.hybrid}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </section>

          {/* k6 Load Testing Table */}
          <section className="rounded-2xl border border-[var(--border)] bg-white p-6">
            <h2 className="text-lg font-semibold text-[var(--ink)]">
              Verified k6 Scaling Benchmarks (1 Worker vs. 4 Workers)
            </h2>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm-ui">
                <thead>
                  <tr className="border-b border-[var(--border)] text-xs uppercase tracking-wider text-[var(--ink-muted)]">
                    <th className="pb-2 pr-4">Scenario</th>
                    <th className="pb-2 pr-4 text-right">1w RPS</th>
                    <th className="pb-2 pr-4 text-right">4w RPS</th>
                    <th className="pb-2 pr-4 text-right">1w p95</th>
                    <th className="pb-2 pr-4 text-right">4w p95</th>
                    <th className="pb-2 text-right">Errors</th>
                  </tr>
                </thead>
                <tbody>
                  {data.benchmarks.k6.map((row) => (
                    <tr
                      key={row.name}
                      className="border-b border-[var(--border)]/60 last:border-0"
                    >
                      <td className="py-2.5 pr-4 font-medium text-[var(--ink)]">
                        {row.name}
                      </td>
                      <td className="tabular py-2.5 pr-4 text-right text-[var(--ink-muted)]">
                        {row.workers_1_rps.toFixed(1)}
                      </td>
                      <td className="tabular py-2.5 pr-4 text-right font-semibold text-[var(--safe)]">
                        {row.workers_4_rps.toFixed(1)}
                      </td>
                      <td className="tabular py-2.5 pr-4 text-right text-[var(--ink-muted)]">
                        {row.workers_1_p95_ms.toFixed(1)} ms
                      </td>
                      <td className="tabular py-2.5 pr-4 text-right font-semibold text-[var(--safe)]">
                        {row.workers_4_p95_ms.toFixed(1)} ms
                      </td>
                      <td className="tabular py-2.5 text-right text-[var(--safe)]">
                        {row.error_rate_pct.toFixed(2)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </main>
  );
}
