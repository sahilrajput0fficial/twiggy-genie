import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { useApp } from "../context/AppContext";
import { CITIES, COMMON_ALLERGENS } from "../lib/format";
import type { DietType } from "../lib/types";

export function AuthModal() {
  const { authOpen, authMode, closeAuth, login, signup } = useApp();
  const [mode, setMode] = useState<"login" | "signup">(authMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState<string>(CITIES[0]);
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState(500);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (authOpen) {
      setMode(authMode);
      setError(null);
    }
  }, [authOpen, authMode]);

  if (!authOpen) return null;

  const toggleAllergen = (item: string) => {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item],
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login({ email: email.trim(), password });
      } else {
        await signup({
          email: email.trim(),
          password,
          city,
          address: address.trim() || null,
          diet,
          allergens,
          budget: Number(budget) || 500,
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-dialog-title"
    >
      <div className="fade-up max-h-[90dvh] w-full max-w-md overflow-y-auto rounded-2xl bg-[var(--surface-elevated)] p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-4">
          <h2 id="auth-dialog-title" className="text-heading font-semibold">
            {mode === "login" ? "Sign in to Twiggy" : "Create your account"}
          </h2>
          <button
            type="button"
            onClick={closeAuth}
            aria-label="Close dialog"
            className="surface-transition rounded-full p-1 text-[var(--ink-muted)] hover:bg-[var(--surface)] hover:text-[var(--ink)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div
          role="tablist"
          aria-label="Authentication mode"
          className="mt-5 grid grid-cols-2 rounded-lg bg-[var(--surface)] p-1"
        >
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`surface-transition rounded-md py-1.5 text-sm-ui font-medium ${
              mode === "login"
                ? "bg-[var(--surface-elevated)] text-[var(--ink)] shadow-xs"
                : "text-[var(--ink-muted)]"
            }`}
          >
            Sign in
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "signup"}
            onClick={() => {
              setMode("signup");
              setError(null);
            }}
            className={`surface-transition rounded-md py-1.5 text-sm-ui font-medium ${
              mode === "signup"
                ? "bg-[var(--surface-elevated)] text-[var(--ink)] shadow-xs"
                : "text-[var(--ink-muted)]"
            }`}
          >
            Sign up
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <label className="block">
            <span className="text-sm-ui font-medium text-[var(--ink)]">
              Email
            </span>
            <input
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-body text-[var(--ink)]"
              placeholder="you@example.com"
            />
          </label>

          <label className="block">
            <span className="text-sm-ui font-medium text-[var(--ink)]">
              Password
            </span>
            <input
              type="password"
              required
              minLength={mode === "signup" ? 8 : 1}
              autoComplete={
                mode === "login" ? "current-password" : "new-password"
              }
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-body text-[var(--ink)]"
              placeholder={
                mode === "signup" ? "At least 8 characters" : "Your password"
              }
            />
          </label>

          {mode === "signup" && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <label className="block">
                  <span className="text-sm-ui font-medium text-[var(--ink)]">
                    City
                  </span>
                  <select
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-body text-[var(--ink)]"
                  >
                    {CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block">
                  <span className="text-sm-ui font-medium text-[var(--ink)]">
                    Order budget (₹)
                  </span>
                  <input
                    type="number"
                    min={50}
                    step={50}
                    value={budget}
                    onChange={(e) => setBudget(Number(e.target.value))}
                    className="tabular mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-body text-[var(--ink)]"
                  />
                </label>
              </div>

              <label className="block">
                <span className="text-sm-ui font-medium text-[var(--ink)]">
                  Diet preference
                </span>
                <select
                  value={diet}
                  onChange={(e) => setDiet(e.target.value as DietType)}
                  className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-body text-[var(--ink)]"
                >
                  <option value="veg">Vegetarian</option>
                  <option value="jain">Jain</option>
                  <option value="eggetarian">Eggetarian</option>
                  <option value="nonveg">Non-vegetarian</option>
                </select>
              </label>

              <label className="block">
                <span className="text-sm-ui font-medium text-[var(--ink)]">
                  Delivery address (optional)
                </span>
                <input
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-body text-[var(--ink)]"
                  placeholder="Street, area, landmark"
                />
              </label>

              <fieldset>
                <legend className="text-sm-ui font-medium text-[var(--ink)]">
                  Allergens to avoid
                </legend>
                <div className="mt-2 flex flex-wrap gap-2">
                  {COMMON_ALLERGENS.map((item) => {
                    const checked = allergens.includes(item);
                    return (
                      <label
                        key={item}
                        className={`surface-transition cursor-pointer rounded-full border px-3 py-1 text-sm-ui ${
                          checked
                            ? "border-[var(--ink)] bg-[var(--ink)] text-white"
                            : "border-[var(--border)] bg-[var(--bg)] text-[var(--ink)]"
                        }`}
                      >
                        <input
                          type="checkbox"
                          className="sr-only"
                          checked={checked}
                          onChange={() => toggleAllergen(item)}
                        />
                        {item}
                      </label>
                    );
                  })}
                </div>
              </fieldset>
            </>
          )}

          {error && (
            <p className="rounded-lg bg-[var(--warn-bg)] px-3 py-2 text-sm-ui text-[var(--warn)]">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="surface-transition w-full rounded-full bg-[var(--accent)] px-5 py-2.5 text-body font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
          >
            {submitting
              ? "Please wait..."
              : mode === "login"
                ? "Sign in"
                : "Create account"}
          </button>
        </form>
      </div>
    </div>
  );
}
