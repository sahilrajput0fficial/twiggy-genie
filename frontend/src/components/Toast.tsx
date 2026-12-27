import { useApp } from "../context/AppContext";

export function Toast() {
  const { toast } = useApp();

  if (!toast) return null;

  const toneClass =
    toast.tone === "error"
      ? "bg-[var(--warn)] text-white"
      : toast.tone === "success"
        ? "bg-[var(--safe)] text-white"
        : "bg-[var(--ink)] text-white";

  return (
    <div
      role="status"
      aria-live="polite"
      className="pointer-events-none fixed bottom-6 left-1/2 z-[70] -translate-x-1/2 px-4"
    >
      <div
        className={`fade-up rounded-full px-5 py-2.5 text-sm-ui font-medium shadow-lg ${toneClass}`}
      >
        {toast.message}
      </div>
    </div>
  );
}
