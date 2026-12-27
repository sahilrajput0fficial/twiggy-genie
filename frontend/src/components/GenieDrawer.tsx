import { Maximize2, Minimize2, X } from "lucide-react";
import { useState } from "react";
import { useApp } from "../context/AppContext";
import { GeniePanel } from "./GeniePanel";

export function GenieDrawer() {
  const { genieOpen, setGenieOpen } = useApp();
  const [expanded, setExpanded] = useState(false);

  if (!genieOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/35 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-label="Twiggy Genie assistant"
    >
      <button
        type="button"
        aria-label="Close Genie overlay"
        className="h-full flex-1 cursor-default"
        onClick={() => setGenieOpen(false)}
      />

      <aside
        className={`drawer-enter relative flex h-full w-full flex-col bg-[var(--bg)] shadow-2xl transition-[max-width] duration-200 ${
          expanded ? "max-w-3xl" : "max-w-lg"
        }`}
      >
        <div className="absolute top-3 right-3 z-10 flex items-center gap-1">
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            aria-label={expanded ? "Shrink Genie panel" : "Expand Genie panel"}
            className="surface-transition hidden rounded-full p-1.5 text-[var(--ink-muted)] hover:bg-violet-100/70 hover:text-violet-700 sm:inline-flex"
          >
            {expanded ? (
              <Minimize2 className="h-4 w-4" />
            ) : (
              <Maximize2 className="h-4 w-4" />
            )}
          </button>
          <button
            type="button"
            onClick={() => setGenieOpen(false)}
            aria-label="Close Genie drawer"
            className="surface-transition rounded-full p-1.5 text-[var(--ink-muted)] hover:bg-[var(--surface)] hover:text-[var(--ink)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="h-full pt-1">
          <GeniePanel compact />
        </div>
      </aside>
    </div>
  );
}
