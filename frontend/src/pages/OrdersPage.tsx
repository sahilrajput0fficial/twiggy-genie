import { ArrowRight, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useApp } from "../context/AppContext";
import { api } from "../lib/api";
import { formatDateTime, formatRupees } from "../lib/format";
import type { OrderResponse } from "../lib/types";

type StatusFilter = "all" | "active" | "delivered" | "cancelled";
type SortOption = "newest" | "oldest" | "total_desc" | "total_asc";

const STATUS_FILTERS: { id: StatusFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "active", label: "Active" },
  { id: "delivered", label: "Delivered" },
  { id: "cancelled", label: "Cancelled" },
];

function statusCategory(status: string): StatusFilter {
  const upper = status.toUpperCase();
  if (upper === "CANCELLED") return "cancelled";
  if (upper === "DELIVERED") return "delivered";
  return "active";
}

export function OrdersPage() {
  const { user, openAuth, showToast } = useApp();
  const navigate = useNavigate();

  const [orders, setOrders] = useState<OrderResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [trackInput, setTrackInput] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [sortBy, setSortBy] = useState<SortOption>("newest");

  useEffect(() => {
    if (!user) {
      setLoading(false);
      return;
    }
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await api.listOrders();
        if (!active) return;
        setOrders(res.orders);
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Could not load your orders.",
        );
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [user]);

  const handleTrackSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = trackInput.trim().replace(/^#/, "");
    if (!cleaned) {
      showToast("Enter an order ID to track", "error");
      return;
    }
    const lower = cleaned.toLowerCase();
    const match = orders.find(
      (o) =>
        o.id.toLowerCase() === lower || o.id.toLowerCase().startsWith(lower),
    );
    navigate(`/orders/${encodeURIComponent(match ? match.id : cleaned)}`);
  };

  const counts = useMemo(() => {
    const result: Record<StatusFilter, number> = {
      all: orders.length,
      active: 0,
      delivered: 0,
      cancelled: 0,
    };
    for (const o of orders) {
      result[statusCategory(o.status)] += 1;
    }
    return result;
  }, [orders]);

  const filteredOrders = useMemo(() => {
    const q = searchQuery.trim().toLowerCase().replace(/^#/, "");
    const list = orders.filter((order) => {
      if (statusFilter !== "all" && statusCategory(order.status) !== statusFilter) {
        return false;
      }
      if (!q) return true;
      if (order.id.toLowerCase().includes(q)) return true;
      return order.items.some((item) => item.name.toLowerCase().includes(q));
    });

    return [...list].sort((a, b) => {
      if (sortBy === "oldest") {
        return new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
      }
      if (sortBy === "total_desc") {
        return b.total - a.total;
      }
      if (sortBy === "total_asc") {
        return a.total - b.total;
      }
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
    });
  }, [orders, statusFilter, searchQuery, sortBy]);

  return (
    <main className="mx-auto max-w-4xl px-4 pt-8 pb-20 sm:px-6 sm:pt-12">
      <h1 className="page-title">Orders</h1>
      <p className="mt-2 text-body text-[var(--ink-muted)]">
        Track active deliveries and review past meals.
      </p>

      {!user ? (
        <div className="mt-8 rounded-2xl bg-[var(--surface)] p-8">
          <p className="text-body text-[var(--ink)]">
            Sign in to view your order history.
          </p>
          <button
            type="button"
            onClick={() => openAuth("login")}
            className="surface-transition mt-4 rounded-full bg-[var(--ink)] px-5 py-2 text-body font-medium text-white hover:bg-[#223831]"
          >
            Sign in
          </button>
        </div>
      ) : (
        <>
          <form
            onSubmit={handleTrackSubmit}
            className="mt-6 flex flex-col gap-2.5 rounded-2xl bg-[var(--surface)] p-4 sm:flex-row sm:items-center"
          >
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[var(--ink-muted)]" />
              <input
                type="text"
                value={trackInput}
                onChange={(e) => setTrackInput(e.target.value)}
                placeholder="Track by order ID (full or first 8 characters)"
                className="w-full rounded-full border border-[var(--border)] bg-[var(--surface-elevated)] py-2 pr-4 pl-10 text-body text-[var(--ink)] placeholder:text-[var(--ink-muted)]"
              />
            </div>
            <button
              type="submit"
              className="surface-transition inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full bg-[var(--ink)] px-5 py-2 text-body font-medium text-white hover:bg-[#223831]"
            >
              Track order
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          {error ? (
            <p className="mt-8 rounded-xl bg-[var(--warn-bg)] p-4 text-body text-[var(--warn)]">
              {error}
            </p>
          ) : loading ? (
            <div className="mt-8 space-y-3">
              {Array.from({ length: 3 }).map((_, i) => (
                <div
                  key={i}
                  className="h-24 w-full rounded-xl bg-[var(--surface)]"
                />
              ))}
            </div>
          ) : orders.length === 0 ? (
            <div className="mt-8 rounded-2xl bg-[var(--surface)] p-8">
              <p className="text-body text-[var(--ink-muted)]">
                You have not placed any orders yet.
              </p>
              <Link
                to="/"
                className="surface-transition mt-4 inline-flex items-center gap-1.5 rounded-full bg-[var(--ink)] px-5 py-2 text-body font-medium text-white hover:bg-[#223831]"
              >
                Browse kitchens
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          ) : (
            <>
              <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="no-scrollbar flex items-center gap-2 overflow-x-auto">
                  {STATUS_FILTERS.map((filter) => {
                    const active = statusFilter === filter.id;
                    return (
                      <button
                        key={filter.id}
                        type="button"
                        onClick={() => setStatusFilter(filter.id)}
                        className={`surface-transition inline-flex shrink-0 items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm-ui font-medium ${
                          active
                            ? "bg-[var(--ink)] text-white"
                            : "bg-[var(--surface)] text-[var(--ink-muted)] hover:bg-[#e3e8e2] hover:text-[var(--ink)]"
                        }`}
                      >
                        <span>{filter.label}</span>
                        <span className="tabular opacity-75">
                          {counts[filter.id]}
                        </span>
                      </button>
                    );
                  })}
                </div>

                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Filter dishes or ID..."
                    className="w-full rounded-full border border-[var(--border)] bg-[var(--surface-elevated)] px-3.5 py-1.5 text-sm-ui text-[var(--ink)] placeholder:text-[var(--ink-muted)] sm:w-44"
                  />
                  <select
                    value={sortBy}
                    onChange={(e) => setSortBy(e.target.value as SortOption)}
                    aria-label="Sort orders"
                    className="rounded-full border border-[var(--border)] bg-[var(--surface-elevated)] px-3 py-1.5 text-sm-ui text-[var(--ink)]"
                  >
                    <option value="newest">Newest</option>
                    <option value="oldest">Oldest</option>
                    <option value="total_desc">Highest total</option>
                    <option value="total_asc">Lowest total</option>
                  </select>
                </div>
              </div>

              {filteredOrders.length === 0 ? (
                <div className="mt-8 rounded-2xl bg-[var(--surface)] p-6 text-body text-[var(--ink-muted)]">
                  <p>No orders match your current filters.</p>
                  <button
                    type="button"
                    onClick={() => {
                      setStatusFilter("all");
                      setSearchQuery("");
                    }}
                    className="mt-3 text-sm-ui font-medium text-[var(--accent)] hover:underline"
                  >
                    Clear filters
                  </button>
                </div>
              ) : (
                <ul className="mt-6 divide-y divide-[var(--border)] border-t border-[var(--border)]">
                  {filteredOrders.map((order) => {
                    const isCancelled =
                      order.status.toUpperCase() === "CANCELLED";
                    const dishPreview = order.items
                      .map((i) => i.name)
                      .slice(0, 3)
                      .join(", ");
                    const extraItems = Math.max(0, order.items.length - 3);
                    return (
                      <li key={order.id}>
                        <Link
                          to={`/orders/${order.id}`}
                          className="group flex flex-col justify-between gap-3 py-5 sm:flex-row sm:items-center"
                        >
                          <div className="min-w-0">
                            <h2 className="text-heading font-semibold text-[var(--ink)] group-hover:text-[var(--accent)]">
                              Order #{order.id.slice(0, 8)}
                            </h2>
                            {dishPreview && (
                              <p className="mt-0.5 truncate text-body text-[var(--ink)]">
                                {dishPreview}
                                {extraItems > 0 ? ` +${extraItems} more` : ""}
                              </p>
                            )}
                            <p className="tabular mt-0.5 text-sm-ui text-[var(--ink-muted)]">
                              {formatDateTime(order.created_at)} ·{" "}
                              {order.items.reduce(
                                (sum, i) => sum + i.quantity,
                                0,
                              )}{" "}
                              items · {order.eta_minutes} min ETA
                            </p>
                          </div>
                          <div className="flex shrink-0 items-center gap-4">
                            <span
                              className={`rounded-full px-3 py-1 text-sm-ui font-medium capitalize ${
                                isCancelled
                                  ? "bg-[var(--warn-bg)] text-[var(--warn)]"
                                  : "bg-[var(--safe-bg)] text-[var(--safe)]"
                              }`}
                            >
                              {order.status.toLowerCase().replace(/_/g, " ")}
                            </span>
                            <span className="tabular text-body font-semibold text-[var(--ink)]">
                              {formatRupees(order.total)}
                            </span>
                          </div>
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              )}
            </>
          )}
        </>
      )}
    </main>
  );
}
