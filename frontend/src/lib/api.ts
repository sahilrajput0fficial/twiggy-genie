import type {
  AuthTokenResponse,
  CartResponse,
  ChatRequest,
  ChatThreadDetailResponse,
  ChatThreadListResponse,
  DishSearchParams,
  DishSearchResponse,
  GenieResponse,
  LoginPayload,
  MemoriesResponse,
  MenuQueryParams,
  MenuResponse,
  OrderListResponse,
  OrderPreviewResponse,
  OrderResponse,
  Profile,
  RestaurantSearchParams,
  RestaurantSearchResponse,
  ResumeRequest,
  SignupPayload,
  UnifiedSearchParams,
  UnifiedSearchResponse,
  UserPreference,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";
const TOKEN_KEY = "twiggy_token";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const authToken = token !== undefined ? token : getStoredToken();
  if (authToken) {
    headers.set("Authorization", `Bearer ${authToken}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.error?.message === "string") {
        detail = data.error.message;
      } else if (typeof data?.detail === "string") {
        detail = data.detail;
      } else if (Array.isArray(data?.detail)) {
        detail = data.detail
          .map((item: { msg?: string }) => item.msg || JSON.stringify(item))
          .join(", ");
      }
    } catch {
      // fall back to status message
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

function buildQuery(params: Record<string, unknown>): string {
  const sp = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      for (const item of value) {
        if (item !== undefined && item !== null && item !== "") {
          sp.append(key, String(item));
        }
      }
    } else {
      sp.set(key, String(value));
    }
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

export interface TelemetrySummary {
  generated_at: string;
  workers_configured: number;
  http: {
    total_requests: number;
    error_requests: number;
    error_rate_pct: number;
    p50_ms: number;
    p95_ms: number;
    p99_ms: number;
    top_routes: Array<{
      method: string;
      path: string;
      requests: number;
      errors: number;
    }>;
  };
  cache: {
    hits: number;
    misses: number;
    hit_rate_pct: number;
    by_namespace: Record<string, { hits: number; misses: number }>;
  };
  rate_limit: {
    blocked_total: number;
    by_bucket: Record<string, number>;
  };
  llm: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    cost_usd: number;
    cost_by_provider: Record<string, number>;
    ttft_p50_ms: number;
    ttft_p95_ms: number;
    fallbacks_total: number;
    fallbacks: Array<{
      from_provider: string;
      to_provider: string;
      count: number;
    }>;
  };
  benchmarks: {
    eval_runs: Array<{
      run: string;
      intents: number;
      final_pass_pct: number;
      deterministic_pass_pct: number;
      semantic_pass_pct: number;
      safety_violations: number;
      avg_tool_calls: number;
      avg_latency_s: number;
    }>;
    search: {
      queries: number;
      baseline_hit_at_5: number;
      hybrid_hit_at_5: number;
      baseline_mrr: number;
      hybrid_mrr: number;
      safety_leaks: number;
      categories: Array<{ name: string; baseline: number; hybrid: number }>;
    };
    k6: Array<{
      name: string;
      workers_1_rps: number;
      workers_4_rps: number;
      workers_1_p95_ms: number;
      workers_4_p95_ms: number;
      error_rate_pct: number;
    }>;
    prompt_injection_tests: { total: number; passed: number };
    backend_pytest_tests: number;
  };
}

export const api = {
  health: () => request<{ ok: boolean }>("/health"),

  signup: (payload: SignupPayload) =>
    request<AuthTokenResponse>(
      "/auth/signup",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      null,
    ),

  login: (payload: LoginPayload) =>
    request<AuthTokenResponse>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      null,
    ),

  getMe: () => request<Profile>("/me"),

  updateMe: (profile: Profile) =>
    request<Profile>("/me", {
      method: "PUT",
      body: JSON.stringify(profile),
    }),

  getMemories: () => request<MemoriesResponse>("/me/memories"),

  saveMemory: (payload: {
    key: string;
    text: string;
    polarity?: "like" | "dislike" | "neutral";
  }) =>
    request<UserPreference>("/me/memories", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteMemory: (key: string) =>
    request<{ ok: boolean; key: string }>(
      `/me/memories/${encodeURIComponent(key)}`,
      { method: "DELETE" },
    ),

  listRestaurants: (params: RestaurantSearchParams = {}) =>
    request<RestaurantSearchResponse>(
      `/restaurants${buildQuery(params as Record<string, unknown>)}`,
    ),

  searchDishes: (params: DishSearchParams = {}) =>
    request<DishSearchResponse>(
      `/restaurants/dishes${buildQuery(params as Record<string, unknown>)}`,
    ),

  search: (params: UnifiedSearchParams = {}) =>
    request<UnifiedSearchResponse>(
      `/search${buildQuery(params as Record<string, unknown>)}`,
    ),

  getMenu: (restaurantId: string, params: MenuQueryParams = {}) =>
    request<MenuResponse>(
      `/restaurants/${encodeURIComponent(restaurantId)}/menu${buildQuery(
        params as Record<string, unknown>,
      )}`,
    ),

  getCart: () => request<CartResponse>("/cart"),

  addCartItem: (dish_id: string, quantity = 1, replace_cart = false) =>
    request<CartResponse>("/cart/items", {
      method: "POST",
      body: JSON.stringify({ dish_id, quantity, replace_cart }),
    }),

  updateCartItem: (dish_id: string, quantity: number) =>
    request<CartResponse>(`/cart/items/${encodeURIComponent(dish_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    }),

  removeCartItem: (dish_id: string) =>
    request<CartResponse>(`/cart/items/${encodeURIComponent(dish_id)}`, {
      method: "DELETE",
    }),

  clearCart: () =>
    request<CartResponse>("/cart", {
      method: "DELETE",
    }),

  previewOrder: () =>
    request<OrderPreviewResponse>("/orders/preview", {
      method: "POST",
    }),

  placeOrder: (confirmation_id: string) =>
    request<OrderResponse>("/orders", {
      method: "POST",
      body: JSON.stringify({ confirmation_id }),
    }),

  listOrders: () => request<OrderListResponse>("/orders"),

  getOrder: (orderId: string) =>
    request<OrderResponse>(`/orders/${encodeURIComponent(orderId)}`),

  cancelOrder: (orderId: string) =>
    request<OrderResponse>(`/orders/${encodeURIComponent(orderId)}/cancel`, {
      method: "POST",
    }),

  listChatThreads: () => request<ChatThreadListResponse>("/chat/threads"),

  getChatThread: (threadId: string) =>
    request<ChatThreadDetailResponse>(
      `/chat/threads/${encodeURIComponent(threadId)}`,
    ),

  deleteChatThread: (threadId: string) =>
    request<{ ok: boolean; id: string }>(
      `/chat/threads/${encodeURIComponent(threadId)}`,
      { method: "DELETE" },
    ),

  chat: (payload: ChatRequest) =>
    request<GenieResponse>("/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  resumeChat: (payload: ResumeRequest) =>
    request<GenieResponse>("/chat/resume", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getTelemetrySummary: () =>
    request<TelemetrySummary>("/telemetry/summary"),

  chatStream: (
    payload: ChatRequest,
    onEvent: (event: string, data: Record<string, unknown>) => void,
    signal?: AbortSignal,
  ) => streamRequest("/chat/stream", payload, onEvent, signal),

  resumeChatStream: (
    payload: ResumeRequest,
    onEvent: (event: string, data: Record<string, unknown>) => void,
    signal?: AbortSignal,
  ) => streamRequest("/chat/resume/stream", payload, onEvent, signal),
};

async function streamRequest(
  path: string,
  body: unknown,
  onEvent: (event: string, data: Record<string, unknown>) => void,
  signal?: AbortSignal,
): Promise<void> {
  const headers = new Headers({
    "Content-Type": "application/json",
    Accept: "text/event-stream",
  });
  const authToken = getStoredToken();
  if (authToken) {
    headers.set("Authorization", `Bearer ${authToken}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
    signal,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") {
        detail = data.detail;
      }
    } catch {
      // ignore parse errors
    }
    throw new ApiError(res.status, detail);
  }

  if (!res.body) {
    throw new ApiError(500, "Streaming response body missing");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sep = buffer.indexOf("\n\n");
    while (sep !== -1) {
      const rawBlock = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      sep = buffer.indexOf("\n\n");

      let event = "message";
      const dataLines: string[] = [];
      for (const line of rawBlock.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          event = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length === 0) continue;
      try {
        onEvent(event, JSON.parse(dataLines.join("\n")) as Record<string, unknown>);
      } catch {
        // ignore malformed chunk
      }
    }
  }
}
