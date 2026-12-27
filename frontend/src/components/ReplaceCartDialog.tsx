import { useApp } from "../context/AppContext";

export function ReplaceCartDialog() {
  const { replacePrompt, confirmReplaceCart, cancelReplaceCart } = useApp();

  if (!replacePrompt) return null;

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/40 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="replace-cart-title"
    >
      <div className="fade-up w-full max-w-sm rounded-2xl bg-[var(--surface-elevated)] p-6 shadow-2xl">
        <h2 id="replace-cart-title" className="text-heading font-semibold">
          Start a new cart?
        </h2>
        <p className="mt-2 text-body text-[var(--ink-muted)]">
          {replacePrompt.message}
        </p>
        <div className="mt-5 flex items-center justify-end gap-3">
          <button
            type="button"
            onClick={cancelReplaceCart}
            className="surface-transition rounded-full px-4 py-2 text-sm-ui font-medium text-[var(--ink)] hover:bg-[var(--surface)]"
          >
            Keep current
          </button>
          <button
            type="button"
            onClick={confirmReplaceCart}
            className="surface-transition rounded-full bg-[var(--accent)] px-4 py-2 text-sm-ui font-semibold text-white hover:bg-[var(--accent-hover)]"
          >
            Replace cart
          </button>
        </div>
      </div>
    </div>
  );
}
