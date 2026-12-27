import {
  Check,
  MessageSquare,
  SquarePen,
  Trash2,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useApp } from "../context/AppContext";
import type { ChatThreadSummary } from "../lib/types";

interface ThreadGroup {
  label: string;
  items: ChatThreadSummary[];
}

function formatRelativeTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMin = Math.floor(diffMs / 60000);

  if (diffMin < 1) return "Just now";
  if (diffMin < 60) return `${diffMin}m ago`;

  const sameDay =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate();

  if (sameDay) {
    return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }

  return date.toLocaleDateString([], { month: "short", day: "numeric" });
}

function groupThreadsByRecency(threads: ChatThreadSummary[]): ThreadGroup[] {
  const now = new Date();
  const startOfToday = new Date(
    now.getFullYear(),
    now.getMonth(),
    now.getDate(),
  ).getTime();
  const startOfYesterday = startOfToday - 86_400_000;

  const today: ChatThreadSummary[] = [];
  const yesterday: ChatThreadSummary[] = [];
  const earlier: ChatThreadSummary[] = [];

  for (const thread of threads) {
    const t = new Date(thread.updated_at || thread.created_at).getTime();
    if (t >= startOfToday) {
      today.push(thread);
    } else if (t >= startOfYesterday) {
      yesterday.push(thread);
    } else {
      earlier.push(thread);
    }
  }

  const groups: ThreadGroup[] = [];
  if (today.length > 0) groups.push({ label: "Today", items: today });
  if (yesterday.length > 0)
    groups.push({ label: "Yesterday", items: yesterday });
  if (earlier.length > 0) groups.push({ label: "Earlier", items: earlier });
  return groups;
}

export function ChatThreadList({
  onSelect,
  onNewChat,
  compact = false,
}: {
  onSelect?: () => void;
  onNewChat?: () => void;
  compact?: boolean;
}) {
  const {
    user,
    openAuth,
    genieThreads,
    genieThreadsLoading,
    genieThreadId,
    selectGenieThread,
    deleteGenieThread,
    resetGenieThread,
  } = useApp();

  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const groups = useMemo(
    () => groupThreadsByRecency(genieThreads),
    [genieThreads],
  );

  const handleNewChat = () => {
    resetGenieThread();
    onNewChat?.();
  };

  const handleSelect = async (threadId: string) => {
    setConfirmDeleteId(null);
    await selectGenieThread(threadId);
    onSelect?.();
  };

  return (
    <div className="flex h-full flex-col">
      <div
        className={`flex items-center justify-between gap-2 border-b border-[var(--border)] ${
          compact ? "px-4 py-3" : "px-4 py-4"
        }`}
      >
        <div className="min-w-0">
          <p className="font-display text-sm font-semibold tracking-tight text-[var(--ink)]">
            Past chats
          </p>
          <p className="tabular text-xs text-[var(--ink-muted)]">
            {user
              ? `${genieThreads.length} ${
                  genieThreads.length === 1 ? "conversation" : "conversations"
                }`
              : "Sign in to save history"}
          </p>
        </div>

        <button
          type="button"
          onClick={handleNewChat}
          className="surface-transition inline-flex shrink-0 items-center gap-1.5 rounded-full bg-[var(--ink)] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#223831]"
        >
          <SquarePen className="h-3.5 w-3.5" />
          New chat
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-2 py-3">
        {!user ? (
          <div className="mx-2 mt-2 rounded-xl border border-dashed border-[var(--border)] bg-[var(--surface-elevated)]/70 p-4 text-center">
            <MessageSquare className="mx-auto h-5 w-5 text-[var(--ink-muted)]" />
            <p className="mt-2 text-sm-ui font-medium text-[var(--ink)]">
              Your chats stay here
            </p>
            <p className="mt-1 text-xs leading-relaxed text-[var(--ink-muted)]">
              Sign in to pick up past meal searches and order threads anytime.
            </p>
            <button
              type="button"
              onClick={() => openAuth("login")}
              className="surface-transition mt-3 rounded-full bg-[var(--ink)] px-4 py-1.5 text-xs font-medium text-white hover:bg-[#223831]"
            >
              Sign in
            </button>
          </div>
        ) : genieThreadsLoading && genieThreads.length === 0 ? (
          <div className="space-y-3 px-2 py-2" aria-label="Loading conversations">
            {[0, 1, 2, 3].map((i) => (
              <div
                key={i}
                className="animate-pulse border-b border-[var(--border)]/70 pb-3"
              >
                <div className="h-3.5 w-3/4 rounded bg-[var(--border)]/70" />
                <div className="mt-2 h-2.5 w-11/12 rounded bg-[var(--border)]/45" />
                <div className="mt-2 h-2 w-1/3 rounded bg-[var(--border)]/35" />
              </div>
            ))}
          </div>
        ) : genieThreads.length === 0 ? (
          <div className="mx-2 mt-2 rounded-xl border border-dashed border-[var(--border)] px-4 py-6 text-center">
            <p className="font-display text-sm font-semibold text-[var(--ink)]">
              Fresh ledger
            </p>
            <p className="mt-1 text-xs leading-relaxed text-[var(--ink-muted)]">
              Start a chat on the right and your recent meal threads will appear
              here.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {groups.map((group) => (
              <section key={group.label} aria-label={group.label}>
                <h3 className="mb-1.5 px-2.5 text-[11px] font-semibold tracking-[0.08em] text-[var(--ink-muted)] uppercase">
                  {group.label}
                </h3>
                <ul className="divide-y divide-[var(--border)]/70">
                  {group.items.map((thread) => {
                    const isActive = thread.id === genieThreadId;
                    const isConfirming = confirmDeleteId === thread.id;

                    return (
                      <li key={thread.id} className="group relative">
                        <div
                          className={`surface-transition relative flex items-start gap-2 rounded-lg px-2.5 py-2.5 ${
                            isActive
                              ? "bg-[var(--surface-elevated)] shadow-[0_1px_2px_rgba(19,34,29,0.06)]"
                              : "hover:bg-[var(--surface-elevated)]/65"
                          }`}
                        >
                          {/* Active ledger indicator bar */}
                          <span
                            aria-hidden="true"
                            className={`absolute top-2 bottom-2 left-0 w-[3px] rounded-full transition-opacity ${
                              isActive
                                ? "bg-[var(--accent)] opacity-100"
                                : "opacity-0"
                            }`}
                          />

                          <button
                            type="button"
                            onClick={() => void handleSelect(thread.id)}
                            className="min-w-0 flex-1 pl-1.5 text-left"
                          >
                            <p
                              className={`truncate text-sm-ui leading-snug ${
                                isActive
                                  ? "font-semibold text-[var(--ink)]"
                                  : "font-medium text-[var(--ink)]"
                              }`}
                            >
                              {thread.title}
                            </p>
                            {thread.last_message_preview && (
                              <p className="mt-0.5 line-clamp-1 text-xs text-[var(--ink-muted)]">
                                {thread.last_message_preview}
                              </p>
                            )}
                            <p className="tabular mt-1 flex items-center gap-1.5 text-[11px] text-[var(--ink-muted)]/90">
                              <span>{formatRelativeTime(thread.updated_at)}</span>
                              <span aria-hidden="true">·</span>
                              <span>
                                {thread.message_count}{" "}
                                {thread.message_count === 1 ? "msg" : "msgs"}
                              </span>
                            </p>
                          </button>

                          {isConfirming ? (
                            <div className="flex shrink-0 items-center gap-1 pt-0.5">
                              <button
                                type="button"
                                aria-label={`Confirm delete ${thread.title}`}
                                onClick={() => {
                                  setConfirmDeleteId(null);
                                  void deleteGenieThread(thread.id);
                                }}
                                className="surface-transition inline-flex h-6 w-6 items-center justify-center rounded-full bg-[var(--warn-bg)] text-[var(--warn)] hover:bg-[var(--accent)] hover:text-white"
                              >
                                <Check className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                aria-label="Cancel delete"
                                onClick={() => setConfirmDeleteId(null)}
                                className="surface-transition inline-flex h-6 w-6 items-center justify-center rounded-full bg-[var(--surface)] text-[var(--ink-muted)] hover:text-[var(--ink)]"
                              >
                                <X className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              aria-label={`Delete chat ${thread.title}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                setConfirmDeleteId(thread.id);
                              }}
                              className="surface-transition mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[var(--ink-muted)] opacity-0 group-focus-within:opacity-100 group-hover:opacity-100 hover:bg-[var(--warn-bg)] hover:text-[var(--warn)] focus:opacity-100"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </section>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
