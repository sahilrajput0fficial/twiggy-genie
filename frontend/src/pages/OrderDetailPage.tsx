import { ArrowLeft } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApp } from "../context/AppContext";
import { api } from "../lib/api";
import { formatDateTime, formatRupees } from "../lib/format";
import type { OrderResponse } from "../lib/types";

export function OrderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { showToast } = useApp();
  const [order, setOrder] = useState<OrderResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const data = await api.getOrder(id!);
        if (!active) return;
        setOrder(data);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Order not found.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [id]);

  const handleCancel = async () => {
    if (!order) return;
    setCancelling(true);
    try {
      const updated = await api.cancelOrder(order.id);
      setOrder(updated);
      showToast("Order cancelled");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Could not cancel order",
        "error",
      );
    } finally {
      setCancelling(false);
    }
  };

  return (
    <main className="mx-auto max-w-3xl px-4 pt-8 pb-20 sm:px-6">
      <Link
        to="/orders"
        className="inline-flex items-center gap-1.5 text-sm-ui font-medium text-[var(--ink-muted)] hover:text-[var(--ink)]"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to orders
      </Link>

      {loading ? (
        <div className="mt-8 h-48 rounded-2xl bg-[var(--surface)]" />
      ) : error || !order ? (
        <p className="mt-6 rounded-xl bg-[var(--warn-bg)] p-5 text-body text-[var(--warn)]">
          {error || "Order not found."}
        </p>
      ) : (
        <section className="mt-6">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border)] pb-6">
            <div>
              <h1 className="page-title">Order #{order.id.slice(0, 8)}</h1>
              <p className="tabular mt-2 text-body text-[var(--ink-muted)]">
                Placed {formatDateTime(order.created_at)} · {order.eta_minutes}{" "}
                min ETA
              </p>
            </div>
            <span
              className={`text-body font-semibold capitalize ${
                order.status.toUpperCase() === "CANCELLED"
                  ? "text-[var(--warn)]"
                  : "text-[var(--safe)]"
              }`}
            >
              {order.status.toLowerCase().replace(/_/g, " ")}
            </span>
          </div>

          <ul className="mt-4 divide-y divide-[var(--border)]">
            {order.items.map((item) => (
              <li
                key={item.dish_id}
                className="flex items-center justify-between gap-4 py-4 text-body"
              >
                <div>
                  <p className="font-medium text-[var(--ink)]">{item.name}</p>
                  <p className="tabular text-sm-ui text-[var(--ink-muted)]">
                    {item.quantity} × {formatRupees(item.price)}
                  </p>
                </div>
                <p className="tabular font-medium text-[var(--ink)]">
                  {formatRupees(item.line_total)}
                </p>
              </li>
            ))}
          </ul>

          <div className="mt-2 flex items-center justify-between border-t border-[var(--border)] pt-4 text-heading font-semibold">
            <span>Total</span>
            <span className="tabular">{formatRupees(order.total)}</span>
          </div>

          <div className="mt-8 flex flex-wrap items-center justify-between gap-4">
            <Link
              to={`/restaurants/${order.restaurant_id}`}
              className="surface-transition rounded-full bg-[var(--surface)] px-5 py-2 text-body font-medium text-[var(--ink)] hover:bg-[#dfe5de]"
            >
              View restaurant menu
            </Link>

            {order.status.toUpperCase() !== "CANCELLED" &&
              order.status.toUpperCase() !== "DELIVERED" && (
              <button
                type="button"
                disabled={cancelling}
                onClick={() => void handleCancel()}
                className="surface-transition rounded-full border border-[var(--warn)]/40 px-5 py-2 text-body font-medium text-[var(--warn)] hover:bg-[var(--warn-bg)] disabled:opacity-60"
              >
                {cancelling ? "Cancelling..." : "Cancel order"}
              </button>
            )}
          </div>
        </section>
      )}
    </main>
  );
}
