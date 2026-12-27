import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { ApiError, api, getStoredToken, setStoredToken } from "../lib/api";
import type {
  CartResponse,
  ChatMessage,
  ChatThreadSummary,
  GenieResponse,
  LoginPayload,
  PendingAction,
  Profile,
  RecommendedDish,
  SignupPayload,
  ToolCallTrace,
} from "../lib/types";

export interface GenieDisplayMessage extends ChatMessage {
  id: string;
  recommended_dish_ids?: string[];
  recommended_dishes?: RecommendedDish[];
  tool_calls?: ToolCallTrace[];
  pending_action?: PendingAction | null;
  pending_confirmation_id?: string | null;
  needs_confirmation?: boolean;
}

interface ReplaceCartPrompt {
  dishId: string;
  quantity: number;
  message: string;
}

interface ToastState {
  id: number;
  message: string;
  tone: "default" | "error" | "success";
}

interface AppContextValue {
  token: string | null;
  user: Profile | null;
  authLoading: boolean;
  authOpen: boolean;
  authMode: "login" | "signup";
  openAuth: (mode?: "login" | "signup") => void;
  closeAuth: () => void;
  login: (payload: LoginPayload) => Promise<void>;
  signup: (payload: SignupPayload) => Promise<void>;
  logout: () => void;
  updateProfile: (profile: Profile) => Promise<Profile>;

  cart: CartResponse | null;
  cartLoading: boolean;
  cartOpen: boolean;
  setCartOpen: (open: boolean) => void;
  refreshCart: () => Promise<void>;
  addToCart: (dishId: string, quantity?: number) => Promise<boolean>;
  updateCartQuantity: (dishId: string, quantity: number) => Promise<void>;
  removeCartItem: (dishId: string) => Promise<void>;
  clearCart: () => Promise<void>;
  replacePrompt: ReplaceCartPrompt | null;
  confirmReplaceCart: () => Promise<void>;
  cancelReplaceCart: () => void;

  genieOpen: boolean;
  setGenieOpen: (open: boolean) => void;
  openGenieWithPrompt: (prompt: string) => void;
  pendingSeedPrompt: string | null;
  clearPendingSeedPrompt: () => void;
  genieThreadId: string | null;
  genieThreads: ChatThreadSummary[];
  genieThreadsLoading: boolean;
  genieThreadSwitching: boolean;
  genieMessages: GenieDisplayMessage[];
  geniePendingAction: PendingAction | null;
  geniePendingConfirmationId: string | null;
  genieLoading: boolean;
  refreshGenieThreads: () => Promise<void>;
  selectGenieThread: (threadId: string) => Promise<void>;
  deleteGenieThread: (threadId: string) => Promise<void>;
  sendGenieMessage: (text: string) => Promise<void>;
  resumeGenieAction: (
    decision: "approve" | "reject",
    message?: string,
  ) => Promise<void>;
  resetGenieThread: () => void;

  toast: ToastState | null;
  showToast: (message: string, tone?: ToastState["tone"]) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

function makeId() {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(() => getStoredToken());
  const [user, setUser] = useState<Profile | null>(null);
  const [authLoading, setAuthLoading] = useState<boolean>(
    () => Boolean(getStoredToken()),
  );
  const [authOpen, setAuthOpen] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "signup">("login");

  const [cart, setCart] = useState<CartResponse | null>(null);
  const [cartLoading, setCartLoading] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);
  const [replacePrompt, setReplacePrompt] = useState<ReplaceCartPrompt | null>(
    null,
  );

  const [genieOpen, setGenieOpen] = useState(false);
  const [pendingSeedPrompt, setPendingSeedPrompt] = useState<string | null>(
    null,
  );
  const [genieThreadId, setGenieThreadId] = useState<string | null>(null);
  const [genieThreads, setGenieThreads] = useState<ChatThreadSummary[]>([]);
  const [genieThreadsLoading, setGenieThreadsLoading] = useState(false);
  const [genieThreadSwitching, setGenieThreadSwitching] = useState(false);
  const [genieMessages, setGenieMessages] = useState<GenieDisplayMessage[]>([]);
  const [geniePendingAction, setGeniePendingAction] =
    useState<PendingAction | null>(null);
  const [geniePendingConfirmationId, setGeniePendingConfirmationId] = useState<
    string | null
  >(null);
  const [genieLoading, setGenieLoading] = useState(false);

  const [toast, setToast] = useState<ToastState | null>(null);

  const showToast = useCallback(
    (message: string, tone: ToastState["tone"] = "default") => {
      const id = Date.now();
      setToast({ id, message, tone });
      window.setTimeout(() => {
        setToast((prev) => (prev?.id === id ? null : prev));
      }, 3200);
    },
    [],
  );

  const logout = useCallback(() => {
    setStoredToken(null);
    setToken(null);
    setUser(null);
    setCart(null);
    setGenieThreadId(null);
    setGenieThreads([]);
    setGenieMessages([]);
    setGeniePendingAction(null);
    setGeniePendingConfirmationId(null);
    showToast("Signed out");
  }, [showToast]);

  const refreshGenieThreads = useCallback(async () => {
    if (!getStoredToken()) {
      setGenieThreads([]);
      return;
    }
    setGenieThreadsLoading(true);
    try {
      const data = await api.listChatThreads();
      setGenieThreads(data.threads);
    } catch {
      // Keep previous list on transient failures
    } finally {
      setGenieThreadsLoading(false);
    }
  }, []);

  const refreshCart = useCallback(async () => {
    if (!getStoredToken()) {
      setCart(null);
      return;
    }
    setCartLoading(true);
    try {
      const data = await api.getCart();
      setCart(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setStoredToken(null);
        setToken(null);
        setUser(null);
        setCart(null);
      }
    } finally {
      setCartLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function hydrate() {
      if (!token) {
        setUser(null);
        setCart(null);
        setAuthLoading(false);
        return;
      }
      setAuthLoading(true);
      try {
        const profile = await api.getMe();
        if (!active) return;
        setUser(profile);
        await Promise.all([refreshCart(), refreshGenieThreads()]);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          setStoredToken(null);
          setToken(null);
          setUser(null);
          setCart(null);
        }
      } finally {
        if (active) setAuthLoading(false);
      }
    }
    hydrate();
    return () => {
      active = false;
    };
  }, [token, refreshCart, refreshGenieThreads]);

  const openAuth = useCallback((mode: "login" | "signup" = "login") => {
    setAuthMode(mode);
    setAuthOpen(true);
  }, []);

  const closeAuth = useCallback(() => {
    setAuthOpen(false);
  }, []);

  const login = useCallback(
    async (payload: LoginPayload) => {
      const res = await api.login(payload);
      setStoredToken(res.token);
      setToken(res.token);
      setAuthOpen(false);
      showToast("Signed in", "success");
    },
    [showToast],
  );

  const signup = useCallback(
    async (payload: SignupPayload) => {
      const res = await api.signup(payload);
      setStoredToken(res.token);
      setToken(res.token);
      setAuthOpen(false);
      showToast("Account created", "success");
    },
    [showToast],
  );

  const updateProfile = useCallback(
    async (profile: Profile) => {
      const updated = await api.updateMe(profile);
      setUser(updated);
      showToast("Preferences saved", "success");
      return updated;
    },
    [showToast],
  );

  const addToCart = useCallback(
    async (dishId: string, quantity = 1): Promise<boolean> => {
      if (!token) {
        openAuth("login");
        showToast("Sign in to add dishes to your cart");
        return false;
      }
      try {
        const updated = await api.addCartItem(dishId, quantity, false);
        setCart(updated);
        showToast("Added to cart", "success");
        return true;
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          setReplacePrompt({
            dishId,
            quantity,
            message:
              err.detail ||
              "Your cart holds dishes from another restaurant. Replace it with this dish?",
          });
          return false;
        }
        showToast(
          err instanceof Error ? err.message : "Could not add dish",
          "error",
        );
        return false;
      }
    },
    [token, openAuth, showToast],
  );

  const confirmReplaceCart = useCallback(async () => {
    if (!replacePrompt) return;
    const { dishId, quantity } = replacePrompt;
    setReplacePrompt(null);
    try {
      const updated = await api.addCartItem(dishId, quantity, true);
      setCart(updated);
      showToast("Cart updated with new restaurant", "success");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Could not replace cart",
        "error",
      );
    }
  }, [replacePrompt, showToast]);

  const cancelReplaceCart = useCallback(() => {
    setReplacePrompt(null);
  }, []);

  const updateCartQuantity = useCallback(
    async (dishId: string, quantity: number) => {
      try {
        const updated = await api.updateCartItem(dishId, quantity);
        setCart(updated);
      } catch (err) {
        showToast(
          err instanceof Error ? err.message : "Could not update quantity",
          "error",
        );
      }
    },
    [showToast],
  );

  const removeCartItem = useCallback(
    async (dishId: string) => {
      try {
        const updated = await api.removeCartItem(dishId);
        setCart(updated);
        showToast("Removed from cart");
      } catch (err) {
        showToast(
          err instanceof Error ? err.message : "Could not remove item",
          "error",
        );
      }
    },
    [showToast],
  );

  const clearCart = useCallback(async () => {
    try {
      const updated = await api.clearCart();
      setCart(updated);
      showToast("Cart cleared");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Could not clear cart",
        "error",
      );
    }
  }, [showToast]);

  const applyGenieStreamEvent = useCallback(
    (
      assistantId: string,
      event: string,
      data: Record<string, unknown>,
    ) => {
      if (event === "meta" && typeof data.thread_id === "string") {
        setGenieThreadId(data.thread_id);
        return;
      }
      if (event === "token" && typeof data.delta === "string") {
        const delta = data.delta;
        setGenieMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, content: m.content + delta } : m,
          ),
        );
        return;
      }
      if (event === "tool_call") {
        const tc = data as unknown as ToolCallTrace;
        setGenieMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? { ...m, tool_calls: [...(m.tool_calls ?? []), tc] }
              : m,
          ),
        );
        return;
      }
      if (event === "interrupt") {
        if (typeof data.thread_id === "string") {
          setGenieThreadId(data.thread_id);
        }
        const pendingAction = (data.pending_action ?? null) as PendingAction | null;
        const pendingCid =
          typeof data.pending_confirmation_id === "string"
            ? data.pending_confirmation_id
            : null;
        setGeniePendingAction(pendingAction);
        setGeniePendingConfirmationId(pendingCid);
        setGenieMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content:
                    m.content ||
                    (pendingAction?.tool_name === "place_order"
                      ? "Your order is ready for review. Please confirm below to place it."
                      : "Please review and confirm to continue."),
                  pending_action: pendingAction,
                  pending_confirmation_id: pendingCid,
                  needs_confirmation: true,
                }
              : m,
          ),
        );
        return;
      }
      if (event === "done") {
        const res = data as unknown as GenieResponse;
        setGenieThreadId(res.thread_id);
        setGeniePendingAction(res.pending_action ?? null);
        setGeniePendingConfirmationId(res.pending_confirmation_id ?? null);
        setGenieMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: res.reply || m.content,
                  recommended_dish_ids: res.recommended_dish_ids,
                  recommended_dishes: res.recommended_dishes,
                  tool_calls: res.tool_calls,
                  pending_action: res.pending_action ?? null,
                  pending_confirmation_id: res.pending_confirmation_id ?? null,
                  needs_confirmation: res.needs_confirmation,
                }
              : m,
          ),
        );
        if (res.tool_calls?.some((tc) => !tc.blocked && /cart|order/i.test(tc.name))) {
          void refreshCart();
        }
        return;
      }
      if (event === "error") {
        const msg =
          typeof data.message === "string"
            ? data.message
            : "Genie is unavailable right now.";
        setGenieMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, content: m.content || msg } : m,
          ),
        );
        showToast(msg, "error");
      }
    },
    [refreshCart, showToast],
  );

  const sendGenieMessage = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed) return;
      if (!token) {
        openAuth("login");
        showToast("Sign in to chat with Twiggy Genie");
        return;
      }

      const historySnapshot: ChatMessage[] = genieMessages.map((m) => ({
        role: m.role,
        content: m.content,
      }));
      const userMsg: GenieDisplayMessage = {
        id: makeId(),
        role: "user",
        content: trimmed,
      };
      const assistantId = makeId();
      const assistantPlaceholder: GenieDisplayMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
        tool_calls: [],
      };
      setGenieMessages((prev) => [...prev, userMsg, assistantPlaceholder]);
      setGenieLoading(true);
      try {
        await api.chatStream(
          {
            message: trimmed,
            history: genieThreadId ? [] : historySnapshot,
            thread_id: genieThreadId,
            pending_confirmation_id: geniePendingConfirmationId,
          },
          (event, data) => applyGenieStreamEvent(assistantId, event, data),
        );
      } catch (err) {
        const msg =
          err instanceof Error
            ? err.message
            : "Genie is unavailable right now.";
        setGenieMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, content: m.content || msg } : m,
          ),
        );
        showToast(msg, "error");
      } finally {
        setGenieLoading(false);
        void refreshGenieThreads();
      }
    },
    [
      token,
      openAuth,
      showToast,
      genieMessages,
      genieThreadId,
      geniePendingConfirmationId,
      applyGenieStreamEvent,
      refreshGenieThreads,
    ],
  );

  const resumeGenieAction = useCallback(
    async (decision: "approve" | "reject", message?: string) => {
      if (!genieThreadId) return;
      const assistantId = makeId();
      setGenieMessages((prev) => [
        ...prev,
        { id: assistantId, role: "assistant", content: "", tool_calls: [] },
      ]);
      setGeniePendingAction(null);
      setGenieLoading(true);
      let hadError = false;
      try {
        await api.resumeChatStream(
          {
            thread_id: genieThreadId,
            decision,
            message: message?.trim() || null,
          },
          (event, data) => {
            if (event === "error") hadError = true;
            applyGenieStreamEvent(assistantId, event, data);
          },
        );
        if (!hadError) {
          showToast(
            decision === "approve" ? "Action approved" : "Action rejected",
            decision === "approve" ? "success" : "default",
          );
        }
      } catch (err) {
        const msg =
          err instanceof Error ? err.message : "Could not resume action";
        setGenieMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, content: m.content || msg } : m,
          ),
        );
        showToast(msg, "error");
      } finally {
        setGenieLoading(false);
        void refreshGenieThreads();
      }
    },
    [genieThreadId, applyGenieStreamEvent, showToast, refreshGenieThreads],
  );

  const selectGenieThread = useCallback(
    async (threadId: string) => {
      if (!token) return;
      if (threadId === genieThreadId && genieMessages.length > 0) return;
      setGenieThreadSwitching(true);
      setGeniePendingAction(null);
      setGeniePendingConfirmationId(null);
      try {
        const detail = await api.getChatThread(threadId);
        setGenieThreadId(detail.thread.id);
        setGenieMessages(
          detail.messages.map((m) => ({
            id: m.id,
            role: m.role,
            content: m.content,
            tool_calls: m.tool_calls,
            recommended_dish_ids: m.recommended_dish_ids,
            recommended_dishes: m.recommended_dishes,
          })),
        );
      } catch (err) {
        showToast(
          err instanceof Error ? err.message : "Could not load conversation",
          "error",
        );
      } finally {
        setGenieThreadSwitching(false);
      }
    },
    [token, genieThreadId, genieMessages.length, showToast],
  );

  const deleteGenieThread = useCallback(
    async (threadId: string) => {
      if (!token) return;
      try {
        await api.deleteChatThread(threadId);
        setGenieThreads((prev) => prev.filter((t) => t.id !== threadId));
        if (genieThreadId === threadId) {
          setGenieThreadId(null);
          setGenieMessages([]);
          setGeniePendingAction(null);
          setGeniePendingConfirmationId(null);
        }
        showToast("Chat deleted");
      } catch (err) {
        showToast(
          err instanceof Error ? err.message : "Could not delete chat",
          "error",
        );
      }
    },
    [token, genieThreadId, showToast],
  );

  const resetGenieThread = useCallback(() => {
    setGenieThreadId(null);
    setGenieMessages([]);
    setGeniePendingAction(null);
    setGeniePendingConfirmationId(null);
  }, []);

  const openGenieWithPrompt = useCallback((prompt: string) => {
    setPendingSeedPrompt(prompt);
    setGenieOpen(true);
  }, []);

  const clearPendingSeedPrompt = useCallback(() => {
    setPendingSeedPrompt(null);
  }, []);

  const value = useMemo<AppContextValue>(
    () => ({
      token,
      user,
      authLoading,
      authOpen,
      authMode,
      openAuth,
      closeAuth,
      login,
      signup,
      logout,
      updateProfile,
      cart,
      cartLoading,
      cartOpen,
      setCartOpen,
      refreshCart,
      addToCart,
      updateCartQuantity,
      removeCartItem,
      clearCart,
      replacePrompt,
      confirmReplaceCart,
      cancelReplaceCart,
      genieOpen,
      setGenieOpen,
      openGenieWithPrompt,
      pendingSeedPrompt,
      clearPendingSeedPrompt,
      genieThreadId,
      genieThreads,
      genieThreadsLoading,
      genieThreadSwitching,
      genieMessages,
      geniePendingAction,
      geniePendingConfirmationId,
      genieLoading,
      refreshGenieThreads,
      selectGenieThread,
      deleteGenieThread,
      sendGenieMessage,
      resumeGenieAction,
      resetGenieThread,
      toast,
      showToast,
    }),
    [
      token,
      user,
      authLoading,
      authOpen,
      authMode,
      openAuth,
      closeAuth,
      login,
      signup,
      logout,
      updateProfile,
      cart,
      cartLoading,
      cartOpen,
      refreshCart,
      addToCart,
      updateCartQuantity,
      removeCartItem,
      clearCart,
      replacePrompt,
      confirmReplaceCart,
      cancelReplaceCart,
      genieOpen,
      openGenieWithPrompt,
      pendingSeedPrompt,
      clearPendingSeedPrompt,
      genieThreadId,
      genieThreads,
      genieThreadsLoading,
      genieThreadSwitching,
      genieMessages,
      geniePendingAction,
      geniePendingConfirmationId,
      genieLoading,
      refreshGenieThreads,
      selectGenieThread,
      deleteGenieThread,
      sendGenieMessage,
      resumeGenieAction,
      resetGenieThread,
      toast,
      showToast,
    ],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useApp must be used inside AppProvider");
  }
  return ctx;
}
