import { X } from "lucide-react";
import { useState } from "react";
import { ChatThreadList } from "../components/ChatThreadList";
import { GeniePanel } from "../components/GeniePanel";

export function GeniePage() {
  const [mobileHistoryOpen, setMobileHistoryOpen] = useState(false);

  return (
    <main className="mx-auto flex h-[calc(100dvh-4rem)] max-w-7xl overflow-hidden bg-[var(--bg)]">
      {/* Desktop persistent ledger rail */}
      <aside
        aria-label="Chat history"
        className="hidden h-full w-72 shrink-0 flex-col border-r border-[var(--border)] bg-[var(--surface)]/65 md:flex lg:w-80"
      >
        <ChatThreadList />
      </aside>

      {/* Mobile slide-over history rail */}
      {mobileHistoryOpen && (
        <div
          className="fixed inset-0 z-50 flex bg-black/35 backdrop-blur-[2px] md:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Chat history drawer"
        >
          <aside className="relative flex h-full w-80 max-w-[85vw] flex-col border-r border-[var(--border)] bg-[var(--surface)] shadow-2xl">
            <button
              type="button"
              onClick={() => setMobileHistoryOpen(false)}
              aria-label="Close chat history"
              className="surface-transition absolute top-3 right-3 z-10 rounded-full p-1.5 text-[var(--ink-muted)] hover:bg-[var(--surface-elevated)] hover:text-[var(--ink)]"
            >
              <X className="h-4 w-4" />
            </button>
            <div className="h-full pr-8">
              <ChatThreadList
                compact
                onSelect={() => setMobileHistoryOpen(false)}
                onNewChat={() => setMobileHistoryOpen(false)}
              />
            </div>
          </aside>
          <button
            type="button"
            aria-label="Close chat history overlay"
            className="h-full flex-1 cursor-default"
            onClick={() => setMobileHistoryOpen(false)}
          />
        </div>
      )}

      {/* Primary conversation canvas */}
      <section className="flex h-full min-w-0 flex-1 flex-col bg-[var(--bg)]">
        <GeniePanel onOpenHistory={() => setMobileHistoryOpen(true)} />
      </section>
    </main>
  );
}
