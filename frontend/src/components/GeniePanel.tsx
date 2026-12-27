import {
  Check,
  ChevronDown,
  ChevronUp,
  History,
  Mic,
  Plus,
  Send,
  ShoppingBag,
  SquarePen,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useApp } from "../context/AppContext";
import { formatRupees } from "../lib/format";
import type { ToolCallTrace } from "../lib/types";
import { ChatMarkdown } from "./ChatMarkdown";
import { ChatThreadList } from "./ChatThreadList";
import { type GenieState, TwiggyMascot } from "./TwiggyMascot";

const STARTER_PROMPTS = [
  "Find mild veg South Indian dinner under ₹350",
  "Suggest high-rated biryani open right now",
  "Show my cart and review before ordering",
  "Check safe Jain-friendly dishes near me",
];

function ToolCallsAccordion({ calls }: { calls: ToolCallTrace[] }) {
  const [open, setOpen] = useState(false);
  if (calls.length === 0) return null;

  return (
    <div className="mt-2.5 border-t border-[var(--border)] pt-2">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-1 text-sm-ui text-[var(--ink-muted)] hover:text-[var(--ink)]"
      >
        <span>
          {calls.length} tool {calls.length === 1 ? "call" : "calls"}
        </span>
        {open ? (
          <ChevronUp className="h-3.5 w-3.5" />
        ) : (
          <ChevronDown className="h-3.5 w-3.5" />
        )}
      </button>
      {open && (
        <ul className="mt-2 space-y-2">
          {calls.map((call, idx) => (
            <li
              key={`${call.name}-${idx}`}
              className={`rounded-lg px-3 py-2 text-sm-ui ${
                call.blocked
                  ? "bg-[var(--warn-bg)] text-[var(--warn)]"
                  : "bg-[var(--bg)] text-[var(--ink-muted)]"
              }`}
            >
              <div className="flex items-center justify-between gap-2 font-medium text-[var(--ink)]">
                <span>{call.name}</span>
                {call.blocked && (
                  <span className="text-[var(--warn)]">Blocked</span>
                )}
              </div>
              {call.result_preview && (
                <p className="mt-1 line-clamp-3 break-words">
                  {call.result_preview}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function GeniePanel({
  compact = false,
  onOpenHistory,
}: {
  compact?: boolean;
  onOpenHistory?: () => void;
}) {
  const {
    user,
    openAuth,
    cart,
    setCartOpen,
    genieThreadId,
    genieThreads,
    genieThreadSwitching,
    genieMessages,
    geniePendingAction,
    genieLoading,
    sendGenieMessage,
    resumeGenieAction,
    resetGenieThread,
    addToCart,
    pendingSeedPrompt,
    clearPendingSeedPrompt,
  } = useApp();

  const [input, setInput] = useState("");
  const [inputFocused, setInputFocused] = useState(false);
  const [approvalNote, setApprovalNote] = useState("");
  const [showCompactHistory, setShowCompactHistory] = useState(false);
  const [celebrate, setCelebrate] = useState(false);
  const prevLoadingRef = useRef(genieLoading);
  const endRef = useRef<HTMLDivElement>(null);

  const lastMessage = genieMessages[genieMessages.length - 1];
  const lastHasError =
    lastMessage?.role === "assistant" &&
    /unavailable|internal error|could not|failed/i.test(lastMessage.content);

  useEffect(() => {
    if (
      prevLoadingRef.current &&
      !genieLoading &&
      lastMessage?.role === "assistant" &&
      !lastHasError
    ) {
      setCelebrate(true);
      const timer = window.setTimeout(() => setCelebrate(false), 2200);
      return () => window.clearTimeout(timer);
    }
    prevLoadingRef.current = genieLoading;
  }, [genieLoading, lastMessage, lastHasError]);

  const genieState: GenieState = genieLoading
    ? lastMessage?.role === "assistant" && lastMessage.content.length > 0
      ? "processing"
      : "thinking"
    : lastHasError
      ? "error"
      : celebrate
        ? "success"
        : inputFocused || input.trim().length > 0
          ? "listening"
          : "idle";

  const activeThreadTitle = useMemo(() => {
    if (!genieThreadId) return null;
    return genieThreads.find((t) => t.id === genieThreadId)?.title ?? null;
  }, [genieThreadId, genieThreads]);

  const cartQtyByDish = useMemo(() => {
    const map: Record<string, number> = {};
    for (const item of cart?.items ?? []) {
      map[item.dish_id] = item.quantity;
    }
    return map;
  }, [cart]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [genieMessages, genieLoading, geniePendingAction]);

  useEffect(() => {
    if (pendingSeedPrompt && user) {
      const prompt = pendingSeedPrompt;
      clearPendingSeedPrompt();
      void sendGenieMessage(prompt);
    } else if (pendingSeedPrompt && !user) {
      setInput(pendingSeedPrompt);
      clearPendingSeedPrompt();
    }
  }, [pendingSeedPrompt, user, clearPendingSeedPrompt, sendGenieMessage]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || genieLoading) return;
    const text = input;
    setInput("");
    await sendGenieMessage(text);
  };

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div
        className={`flex items-center justify-between gap-3 border-b border-[var(--border)] bg-gradient-to-r from-[#fff6ee] via-[var(--bg)] to-[#eef3ef] ${
          compact ? "px-5 py-3.5 pr-20" : "px-4 py-4 sm:px-6"
        }`}
      >
        <div className="flex min-w-0 items-center gap-2.5">
          {!compact && onOpenHistory && (
            <button
              type="button"
              onClick={onOpenHistory}
              aria-label="Open chat history"
              className="surface-transition inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink)] hover:bg-[var(--surface)] md:hidden"
            >
              <History className="h-4 w-4" />
            </button>
          )}
          <TwiggyMascot state={genieState} size={42} />
          <div className="min-w-0">
            <h2 className="truncate text-heading font-semibold">
              {activeThreadTitle || "Twiggy Genie"}
            </h2>
            <p className="truncate text-sm-ui text-[var(--ink-muted)]">
              {genieState === "thinking"
                ? "Thinking of the best safe picks..."
                : genieState === "processing"
                  ? "Putting your answer together..."
                  : genieState === "listening"
                    ? "Listening — tell me what you're craving."
                    : genieState === "success"
                      ? "All set! Let me know what's next."
                      : genieState === "error"
                        ? "Something went wrong — please try again."
                        : activeThreadTitle
                          ? "Continuing saved conversation · pauses before ordering"
                          : "Respects your diet, allergens, and budget."}
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          {compact && (
            <button
              type="button"
              onClick={() => setShowCompactHistory((v) => !v)}
              aria-pressed={showCompactHistory}
              className={`surface-transition inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm-ui font-medium ${
                showCompactHistory
                  ? "bg-[var(--ink)] text-white"
                  : "text-[var(--ink-muted)] hover:bg-[var(--surface)] hover:text-[var(--ink)]"
              }`}
            >
              <History className="h-3.5 w-3.5" />
              <span>Chats</span>
              {genieThreads.length > 0 && (
                <span
                  className={`tabular rounded-full px-1.5 text-[11px] leading-4 ${
                    showCompactHistory
                      ? "bg-white/20 text-white"
                      : "bg-[var(--surface)] text-[var(--ink-muted)]"
                  }`}
                >
                  {genieThreads.length}
                </span>
              )}
            </button>
          )}
          {genieMessages.length > 0 && !showCompactHistory && (
            <button
              type="button"
              onClick={() => {
                setShowCompactHistory(false);
                resetGenieThread();
              }}
              className="surface-transition inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm-ui text-[var(--ink-muted)] hover:bg-[var(--surface)] hover:text-[var(--ink)]"
            >
              <SquarePen className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">New chat</span>
            </button>
          )}
        </div>
      </div>

      {compact && showCompactHistory ? (
        <div className="fade-up min-h-0 flex-1 bg-[var(--surface)]/55">
          <ChatThreadList
            compact
            onSelect={() => setShowCompactHistory(false)}
            onNewChat={() => setShowCompactHistory(false)}
          />
        </div>
      ) : (
        <>
          <div
            className={`flex-1 overflow-y-auto ${
              compact ? "px-5 py-5" : "px-4 py-6 sm:px-6"
            }`}
          >
            <div className={compact ? "" : "mx-auto max-w-3xl"}>
        {!user && (
          <div className="mb-6 rounded-xl bg-[var(--surface)] p-4">
            <p className="text-body text-[var(--ink)]">
              Sign in so Genie can search safe dishes using your saved diet,
              allergens, and budget.
            </p>
            <button
              type="button"
              onClick={() => openAuth("login")}
              className="surface-transition mt-3 rounded-full bg-[var(--ink)] px-4 py-1.5 text-sm-ui font-medium text-white hover:bg-[#223831]"
            >
              Sign in
            </button>
          </div>
        )}

        {genieThreadSwitching ? (
          <div className="space-y-4 py-4" aria-label="Loading conversation">
            <div className="ml-auto h-11 w-2/3 animate-pulse rounded-2xl bg-[var(--surface)]" />
            <div className="h-24 w-4/5 animate-pulse rounded-2xl bg-[var(--surface)]" />
            <div className="ml-auto h-10 w-1/2 animate-pulse rounded-2xl bg-[var(--surface)]" />
          </div>
        ) : genieMessages.length === 0 ? (
          <div className="space-y-4">
            <p className="text-body text-[var(--ink-muted)]">
              Ask for dishes by mood, spice level, prep time, or budget. Genie
              always pauses for your approval before placing an order.
            </p>
            <div className="grid gap-2 sm:grid-cols-2">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void sendGenieMessage(prompt)}
                  className="surface-transition rounded-xl bg-[var(--surface)] px-4 py-3 text-left text-sm-ui font-medium text-[var(--ink)] hover:bg-[#e3e8e2]"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {genieMessages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${
                  msg.role === "user" ? "justify-end" : "justify-start"
                }`}
              >
                <div
                  className={`max-w-[88%] rounded-2xl px-4 py-3 text-body ${
                    msg.role === "user"
                      ? "bg-[var(--ink)] text-white shadow-sm"
                      : "border border-[var(--border)] bg-[var(--surface)] text-[var(--ink)]"
                  }`}
                >
                  {msg.role === "assistant" ? (
                    msg.content ? (
                      <ChatMarkdown content={msg.content} />
                    ) : genieLoading && msg.id === lastMessage?.id ? (
                      <span className="inline-flex items-center gap-2 text-sm-ui text-[var(--ink-muted)]">
                        <TwiggyMascot state="thinking" size={28} />
                        Thinking...
                      </span>
                    ) : (
                      <p className="text-sm-ui text-[var(--ink-muted)]">
                        No response received. Check your orders or try again.
                      </p>
                    )
                  ) : (
                    <p className="whitespace-pre-wrap">{msg.content}</p>
                  )}

                  {msg.recommended_dishes && msg.recommended_dishes.length > 0 ? (
                    <div className="mt-3 space-y-2">
                      <div className="flex flex-wrap gap-2">
                        {msg.recommended_dishes.map((dish) => {
                          const qtyInCart = cartQtyByDish[dish.id] ?? 0;
                          const inCart = qtyInCart > 0;
                          return (
                            <button
                              key={dish.id}
                              type="button"
                              disabled={!dish.safe && !inCart}
                              title={
                                inCart
                                  ? `${dish.name} is in your cart (${qtyInCart}). Click to view cart.`
                                  : dish.safe
                                    ? `Add ${dish.name} from ${dish.restaurant_name}`
                                    : "Blocked by dietary preferences or closed"
                              }
                              onClick={() =>
                                inCart
                                  ? setCartOpen(true)
                                  : void addToCart(dish.id, 1)
                              }
                              className={`surface-transition inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm-ui font-medium disabled:cursor-not-allowed disabled:opacity-50 ${
                                inCart
                                  ? "border border-[var(--safe)]/30 bg-[var(--safe-bg)] text-[var(--safe)] hover:bg-[#d8ede4]"
                                  : "bg-[var(--surface-elevated)] text-[var(--ink)] hover:bg-[var(--accent)] hover:text-white"
                              }`}
                            >
                              {inCart ? (
                                <Check className="h-3.5 w-3.5 shrink-0" />
                              ) : (
                                <Plus className="h-3.5 w-3.5 shrink-0" />
                              )}
                              <span>{dish.name}</span>
                              <span className="tabular opacity-75">
                                {inCart ? `×${qtyInCart}` : formatRupees(dish.price)}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                      {msg.recommended_dishes.some(
                        (d) => (cartQtyByDish[d.id] ?? 0) > 0,
                      ) && (
                        <button
                          type="button"
                          onClick={() => setCartOpen(true)}
                          className="inline-flex items-center gap-1 text-sm-ui font-medium text-[var(--safe)] hover:underline"
                        >
                          <ShoppingBag className="h-3.5 w-3.5" />
                          View cart
                        </button>
                      )}
                    </div>
                  ) : (
                    msg.recommended_dish_ids &&
                    msg.recommended_dish_ids.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-2">
                        {msg.recommended_dish_ids.map((dishId) => (
                          <button
                            key={dishId}
                            type="button"
                            onClick={() => void addToCart(dishId, 1)}
                            className="surface-transition inline-flex items-center gap-1 rounded-full bg-[var(--surface-elevated)] px-3 py-1 text-sm-ui font-medium text-[var(--ink)] hover:bg-[var(--accent)] hover:text-white"
                          >
                            <Plus className="h-3.5 w-3.5" />
                            <span className="tabular">Add {dishId}</span>
                          </button>
                        ))}
                      </div>
                    )
                  )}

                  {msg.tool_calls && msg.tool_calls.length > 0 && (
                    <ToolCallsAccordion calls={msg.tool_calls} />
                  )}
                </div>
              </div>
            ))}

            {geniePendingAction && (() => {
              const isOrder = geniePendingAction.tool_name === "place_order";
              const rawCid = geniePendingAction.args?.confirmation_id;
              const shortRef =
                typeof rawCid === "string" && rawCid.length >= 8
                  ? rawCid.slice(0, 8)
                  : null;
              const hasCartSummary = isOrder && cart && cart.items.length > 0;

              return (
                <div className="fade-up rounded-2xl border border-[var(--border)] bg-[var(--surface-elevated)] p-5 shadow-sm">
                  <div className="flex items-start gap-3">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--safe-bg)] text-[var(--safe)]">
                      <ShoppingBag className="h-4.5 w-4.5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-baseline justify-between gap-2">
                        <p className="text-body font-semibold text-[var(--ink)]">
                          {isOrder ? "Confirm your order" : "Please confirm"}
                        </p>
                        {shortRef && (
                          <span className="tabular text-xs text-[var(--ink-muted)]">
                            Ref #{shortRef}
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 text-sm-ui text-[var(--ink-muted)]">
                        {isOrder
                          ? cart?.restaurant
                            ? `From ${cart.restaurant.name}${cart.eta_minutes ? ` · ~${cart.eta_minutes} min delivery` : ""}`
                            : "Review your order below before we place it."
                          : "Please confirm to continue."}
                      </p>

                      {hasCartSummary && (
                        <div className="mt-3 rounded-xl bg-[var(--surface)] px-3.5 py-2.5 text-sm-ui">
                          <ul className="space-y-1.5">
                            {cart.items.map((item) => (
                              <li
                                key={item.dish_id}
                                className="flex items-center justify-between gap-3"
                              >
                                <span className="truncate text-[var(--ink)]">
                                  {item.quantity} × {item.name}
                                </span>
                                <span className="tabular shrink-0 text-[var(--ink-muted)]">
                                  {formatRupees(item.line_total)}
                                </span>
                              </li>
                            ))}
                          </ul>
                          <div className="mt-2.5 flex items-center justify-between border-t border-[var(--border)] pt-2 font-semibold text-[var(--ink)]">
                            <span>Total</span>
                            <span className="tabular">
                              {formatRupees(cart.subtotal)}
                            </span>
                          </div>
                        </div>
                      )}

                      <input
                        type="text"
                        value={approvalNote}
                        onChange={(e) => setApprovalNote(e.target.value)}
                        placeholder="Optional note (e.g., change something first)"
                        className="mt-3 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm-ui text-[var(--ink)] placeholder:text-[var(--ink-muted)]"
                      />

                      <div className="mt-3.5 flex flex-wrap items-center gap-2.5">
                        <button
                          type="button"
                          disabled={genieLoading}
                          onClick={async () => {
                            const note = approvalNote;
                            setApprovalNote("");
                            await resumeGenieAction("approve", note);
                          }}
                          className="surface-transition inline-flex items-center gap-1.5 rounded-full bg-[var(--safe)] px-5 py-2 text-sm-ui font-semibold text-white hover:bg-[#0b563e] disabled:opacity-60"
                        >
                          <Check className="h-4 w-4" />
                          {hasCartSummary
                            ? `Place order · ${formatRupees(cart.subtotal)}`
                            : isOrder
                              ? "Place order"
                              : "Confirm"}
                        </button>
                        <button
                          type="button"
                          disabled={genieLoading}
                          onClick={async () => {
                            const note = approvalNote;
                            setApprovalNote("");
                            await resumeGenieAction("reject", note);
                          }}
                          className="surface-transition inline-flex items-center gap-1.5 rounded-full bg-[var(--surface)] px-4 py-2 text-sm-ui font-medium text-[var(--ink)] hover:bg-[#e1e6e0] disabled:opacity-60"
                        >
                          Not now
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              );
            })()}

            {genieLoading &&
              genieMessages[genieMessages.length - 1]?.role !== "assistant" && (
              <p className="text-sm-ui text-[var(--ink-muted)]">
                Genie is checking menus and preferences...
              </p>
            )}
            <div ref={endRef} />
          </div>
        )}
            </div>
          </div>

          <form
            onSubmit={handleSubmit}
            className={`border-t border-[var(--border)] ${
              compact
                ? "bg-[var(--surface-elevated)] px-5 py-3.5"
                : "bg-[var(--bg)] px-4 py-4 sm:px-6"
            }`}
          >
            <div
              className={`flex items-center gap-2 ${
                compact ? "" : "mx-auto max-w-3xl"
              }`}
            >
              <input
                type="text"
                value={input}
                onFocus={() => setInputFocused(true)}
                onBlur={() => setInputFocused(false)}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask Genie for a meal, filter, or order..."
                className="flex-1 rounded-full border border-[var(--border)] bg-[var(--surface-elevated)] px-4 py-2.5 text-body text-[var(--ink)] placeholder:text-[var(--ink-muted)]"
              />
              <button
                type="button"
                disabled
                title="Voice input coming soon"
                aria-label="Voice input coming soon"
                className="inline-flex h-11 w-11 shrink-0 cursor-not-allowed items-center justify-center rounded-full border border-[var(--border)] bg-[var(--surface)] text-[var(--ink-muted)] opacity-60"
              >
                <Mic className="h-4 w-4" />
              </button>
              <button
                type="submit"
                disabled={genieLoading || !input.trim()}
                aria-label="Send message to Genie"
                className="surface-transition inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[var(--accent)] text-white shadow-sm hover:bg-[var(--accent-hover)] disabled:opacity-50"
              >
                <Send className="h-4 w-4" />
              </button>
            </div>
          </form>
        </>
      )}
    </div>
  );
}
