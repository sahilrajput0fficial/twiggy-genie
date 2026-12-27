import { Minus, Plus, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useApp } from "../context/AppContext";
import { api } from "../lib/api";
import { formatDateTime, formatRupees } from "../lib/format";
import type { OrderPreviewResponse } from "../lib/types";

export function CartDrawer() {
  const {
    user,
    cart,
    cartOpen,
    setCartOpen,
    updateCartQuantity,
    removeCartItem,
    clearCart,
    refreshCart,
    openAuth,
    showToast,
  } = useApp();
  const navigate = useNavigate();

  const [preview, setPreview] = useState<OrderPreviewResponse | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!cartOpen) {
      setPreview(null);
    }
  }, [cartOpen]);

  useEffect(() => {
    setPreview(null);
  }, [cart?.cart_hash]);

  if (!cartOpen) return null;

  const overBudget =
    cart !== null &&
    cart.max_order_total > 0 &&
    cart.subtotal > cart.max_order_total;

  const handlePreview = async () => {
    setBusy(true);
    try {
      const data = await api.previewOrder();
      setPreview(data);
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Could not preview order",
        "error",
      );
    } finally {
      setBusy(false);
    }
  };

  const handlePlaceOrder = async () => {
    if (!preview) return;
    setBusy(true);
    try {
      const order = await api.placeOrder(preview.confirmation_id);
      setPreview(null);
      await refreshCart();
      setCartOpen(false);
      showToast("Order placed", "success");
      navigate(`/orders/${order.id}`);
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Could not place order",
        "error",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/35 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-label="Your cart"
    >
      <button
        type="button"
        aria-label="Close cart overlay"
        className="h-full flex-1 cursor-default"
        onClick={() => setCartOpen(false)}
      />

      <aside className="drawer-enter flex h-full w-full max-w-md flex-col bg-[var(--bg)] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[var(--border)] px-6 py-4">
          <div>
            <h2 className="text-heading font-semibold">Your cart</h2>
            {cart?.restaurant && (
              <Link
                to={`/restaurants/${cart.restaurant.id}`}
                onClick={() => setCartOpen(false)}
                className="text-sm-ui text-[var(--ink-muted)] hover:text-[var(--accent)]"
              >
                {cart.restaurant.name}
              </Link>
            )}
          </div>
          <button
            type="button"
            onClick={() => setCartOpen(false)}
            aria-label="Close cart"
            className="surface-transition rounded-full p-1.5 text-[var(--ink-muted)] hover:bg-[var(--surface)] hover:text-[var(--ink)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-5">
          {!user ? (
            <div className="py-16 text-center">
              <p className="text-body text-[var(--ink-muted)]">
                Sign in to save dishes and place orders.
              </p>
              <button
                type="button"
                onClick={() => {
                  setCartOpen(false);
                  openAuth("login");
                }}
                className="surface-transition mt-4 rounded-full bg-[var(--ink)] px-5 py-2 text-body font-medium text-white hover:bg-[#223831]"
              >
                Sign in
              </button>
            </div>
          ) : !cart || cart.items.length === 0 ? (
            <div className="py-16 text-center">
              <p className="text-body text-[var(--ink-muted)]">
                Your cart is empty. Pick a dish from any restaurant or ask Genie
                to build a meal.
              </p>
              <button
                type="button"
                onClick={() => setCartOpen(false)}
                className="surface-transition mt-4 rounded-full bg-[var(--surface)] px-5 py-2 text-body font-medium text-[var(--ink)] hover:bg-[#dfe5de]"
              >
                Browse restaurants
              </button>
            </div>
          ) : (
            <div className="space-y-4">
              <ul className="divide-y divide-[var(--border)]">
                {cart.items.map((item) => (
                  <li
                    key={item.dish_id}
                    className="flex items-start justify-between gap-4 py-4 first:pt-0"
                  >
                    <div className="min-w-0">
                      <p className="text-body font-medium text-[var(--ink)]">
                        {item.name}
                      </p>
                      <p className="tabular mt-0.5 text-sm-ui text-[var(--ink-muted)]">
                        {formatRupees(item.price)} each
                        {item.allergens.length > 0
                          ? ` · Contains ${item.allergens.join(", ")}`
                          : ""}
                      </p>
                      <div className="mt-2.5 flex items-center gap-3">
                        <div className="inline-flex items-center rounded-full border border-[var(--border)] bg-[var(--surface-elevated)]">
                          <button
                            type="button"
                            aria-label={`Decrease quantity of ${item.name}`}
                            onClick={() =>
                              updateCartQuantity(
                                item.dish_id,
                                item.quantity - 1,
                              )
                            }
                            className="p-1.5 text-[var(--ink)] hover:text-[var(--accent)]"
                          >
                            <Minus className="h-3.5 w-3.5" />
                          </button>
                          <span className="tabular min-w-[1.5rem] text-center text-sm-ui font-medium">
                            {item.quantity}
                          </span>
                          <button
                            type="button"
                            aria-label={`Increase quantity of ${item.name}`}
                            onClick={() =>
                              updateCartQuantity(
                                item.dish_id,
                                item.quantity + 1,
                              )
                            }
                            className="p-1.5 text-[var(--ink)] hover:text-[var(--accent)]"
                          >
                            <Plus className="h-3.5 w-3.5" />
                          </button>
                        </div>

                        <button
                          type="button"
                          onClick={() => removeCartItem(item.dish_id)}
                          aria-label={`Remove ${item.name}`}
                          className="text-[var(--ink-muted)] hover:text-[var(--warn)]"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                    <p className="tabular shrink-0 text-body font-medium text-[var(--ink)]">
                      {formatRupees(item.line_total)}
                    </p>
                  </li>
                ))}
              </ul>

              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={clearCart}
                  className="text-sm-ui text-[var(--ink-muted)] hover:text-[var(--warn)]"
                >
                  Clear cart
                </button>
              </div>

              {overBudget && (
                <p className="rounded-xl bg-[var(--warn-bg)] px-4 py-3 text-sm-ui text-[var(--warn)]">
                  Subtotal exceeds the maximum order limit of{" "}
                  <span className="tabular font-semibold">
                    {formatRupees(cart.max_order_total)}
                  </span>
                  . Remove an item or lower quantities to continue.
                </p>
              )}

              {preview && (
                <div className="rounded-xl bg-[var(--surface)] p-4">
                  <p className="text-body font-semibold text-[var(--ink)]">
                    Order preview ready
                  </p>
                  <dl className="mt-2 space-y-1 text-sm-ui text-[var(--ink-muted)]">
                    <div className="flex justify-between">
                      <dt>Confirmation ID</dt>
                      <dd className="tabular font-medium text-[var(--ink)]">
                        {preview.confirmation_id.slice(0, 12)}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Total payable</dt>
                      <dd className="tabular font-semibold text-[var(--ink)]">
                        {formatRupees(preview.total)}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Estimated delivery</dt>
                      <dd className="tabular text-[var(--ink)]">
                        {preview.eta_minutes} min
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Quote expires</dt>
                      <dd className="tabular text-[var(--ink)]">
                        {formatDateTime(preview.expires_at)}
                      </dd>
                    </div>
                  </dl>
                </div>
              )}
            </div>
          )}
        </div>

        {user && cart && cart.items.length > 0 && (
          <div className="border-t border-[var(--border)] bg-[var(--surface-elevated)] px-6 py-4">
            <div className="flex items-center justify-between text-body">
              <span className="text-[var(--ink-muted)]">
                Subtotal
                {cart.eta_minutes ? ` · ${cart.eta_minutes} min` : ""}
              </span>
              <span className="tabular font-semibold text-[var(--ink)]">
                {formatRupees(preview ? preview.total : cart.subtotal)}
              </span>
            </div>

            {preview ? (
              <button
                type="button"
                disabled={busy}
                onClick={handlePlaceOrder}
                className="surface-transition mt-3 w-full rounded-full bg-[var(--accent)] px-5 py-2.5 text-body font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
              >
                {busy
                  ? "Placing order..."
                  : `Confirm and pay ${formatRupees(preview.total)}`}
              </button>
            ) : (
              <button
                type="button"
                disabled={busy || overBudget}
                onClick={handlePreview}
                className="surface-transition mt-3 w-full rounded-full bg-[var(--ink)] px-5 py-2.5 text-body font-semibold text-white hover:bg-[#223831] disabled:opacity-50"
              >
                {busy ? "Preparing preview..." : "Review order"}
              </button>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}
