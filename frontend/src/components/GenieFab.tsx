import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useApp } from "../context/AppContext";
import { type GenieState, TwiggyMascot } from "./TwiggyMascot";

export function GenieFab() {
  const { pathname } = useLocation();
  const { genieOpen, setGenieOpen, genieLoading, geniePendingAction } =
    useApp();

  const [hovered, setHovered] = useState(false);
  const [bubbleDismissed, setBubbleDismissed] = useState(false);
  const [showIntro, setShowIntro] = useState(false);

  useEffect(() => {
    const showTimer = window.setTimeout(() => setShowIntro(true), 900);
    const hideTimer = window.setTimeout(() => setShowIntro(false), 6500);
    return () => {
      window.clearTimeout(showTimer);
      window.clearTimeout(hideTimer);
    };
  }, []);

  if (genieOpen || pathname === "/genie") return null;

  const state: GenieState = genieLoading
    ? "processing"
    : geniePendingAction
      ? "listening"
      : hovered
        ? "listening"
        : "idle";

  const bubbleText = geniePendingAction
    ? "Ready to confirm your order"
    : genieLoading
      ? "Finding safe picks..."
      : "Hungry? Ask Genie";

  const showBubble =
    Boolean(geniePendingAction) ||
    genieLoading ||
    hovered ||
    (showIntro && !bubbleDismissed);

  return (
    <div
      className="fixed right-4 bottom-4 z-40 flex flex-col items-end gap-1.5 sm:right-6 sm:bottom-6"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      {/* Interactive speech bubble */}
      <div
        className={`surface-transition flex items-center gap-2 rounded-2xl rounded-br-sm border border-[var(--border)] bg-[var(--surface-elevated)] px-3.5 py-2 text-sm-ui font-medium text-[var(--ink)] shadow-md shadow-black/10 ${
          showBubble
            ? "pointer-events-auto translate-y-0 opacity-100"
            : "pointer-events-none translate-y-2 opacity-0"
        }`}
      >
        <button
          type="button"
          onClick={() => setGenieOpen(true)}
          className="flex items-center gap-2 text-left whitespace-nowrap hover:text-[var(--accent)]"
        >
          {geniePendingAction && (
            <span
              aria-hidden="true"
              className="h-2 w-2 shrink-0 rounded-full bg-[var(--accent)]"
            />
          )}
          <span>{bubbleText}</span>
        </button>
        {!geniePendingAction && !genieLoading && (
          <button
            type="button"
            aria-label="Dismiss greeting"
            onClick={(e) => {
              e.stopPropagation();
              setBubbleDismissed(true);
              setShowIntro(false);
              setHovered(false);
            }}
            className="rounded-full p-0.5 text-[var(--ink-muted)] hover:bg-[var(--surface)] hover:text-[var(--ink)]"
          >
            <X className="h-3 w-3" />
          </button>
        )}
      </div>

      {/* Floating Genie launcher */}
      <button
        type="button"
        onClick={() => setGenieOpen(true)}
        aria-label="Open Twiggy Genie assistant"
        className="group relative flex h-32 w-32 items-center justify-center rounded-full bg-transparent focus-visible:outline-[var(--accent)]"
      >
        {/* Warm ambient ground glow beneath genie's tail */}
        <span
          aria-hidden="true"
          className={`pointer-events-none absolute bottom-1 h-5 w-16 rounded-full bg-amber-400/35 blur-md transition-all duration-300 ${
            hovered || genieLoading
              ? "scale-125 bg-[var(--accent)]/40 opacity-100"
              : "opacity-70"
          }`}
        />

        {/* Attention pulse ring when an order awaits approval */}
        {geniePendingAction && (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute inset-3 animate-ping rounded-full border-2 border-[var(--accent)]/50"
          />
        )}

        <TwiggyMascot
          state={state}
          size={state === "idle" ? 88 : 74}
          className="relative z-10 drop-shadow-[0_8px_16px_rgba(19,34,29,0.22)] transition-transform duration-200 ease-out group-hover:-translate-y-1.5 group-hover:scale-105 group-active:scale-95"
        />

        {geniePendingAction && (
          <span
            aria-hidden="true"
            className="absolute top-2 right-2 z-20 h-3.5 w-3.5 rounded-full border-2 border-white bg-[var(--accent)] shadow-sm"
          />
        )}
      </button>
    </div>
  );
}
