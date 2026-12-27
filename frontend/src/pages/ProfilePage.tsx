import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { useApp } from "../context/AppContext";
import { api } from "../lib/api";
import { CITIES, COMMON_ALLERGENS } from "../lib/format";
import type { DietType, OrderTasteSummary, UserPreference } from "../lib/types";

export function ProfilePage() {
  const { user, openAuth, updateProfile, logout, showToast } = useApp();

  const [city, setCity] = useState<string>(CITIES[0]);
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState(500);
  const [saving, setSaving] = useState(false);
  const [memories, setMemories] = useState<UserPreference[]>([]);
  const [orderSummary, setOrderSummary] = useState<OrderTasteSummary | null>(null);
  const [memoriesLoading, setMemoriesLoading] = useState(false);

  useEffect(() => {
    if (!user) return;
    setCity(user.city);
    setAddress(user.address ?? "");
    setDiet(user.diet);
    setAllergens(user.allergens);
    setBudget(user.budget);
  }, [user]);

  useEffect(() => {
    if (!user) {
      setMemories([]);
      setOrderSummary(null);
      return;
    }
    let active = true;
    setMemoriesLoading(true);
    api
      .getMemories()
      .then((res) => {
        if (!active) return;
        setMemories(res.preferences);
        setOrderSummary(res.order_history_summary);
      })
      .catch(() => {
        // leave empty on error
      })
      .finally(() => {
        if (active) setMemoriesLoading(false);
      });
    return () => {
      active = false;
    };
  }, [user]);

  const handleDeleteMemory = async (key: string) => {
    try {
      await api.deleteMemory(key);
      setMemories((prev) => prev.filter((m) => m.key !== key));
      showToast("Preference removed");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Could not remove preference",
        "error",
      );
    }
  };

  const toggleAllergen = (item: string) => {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item],
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await updateProfile({
        city,
        address: address.trim() || null,
        diet,
        allergens,
        budget: Number(budget) || 500,
      });
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Could not save profile",
        "error",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <main className="mx-auto max-w-2xl px-4 pt-8 pb-20 sm:px-6 sm:pt-12">
      <h1 className="page-title">Preferences</h1>
      <p className="mt-2 text-body text-[var(--ink-muted)]">
        Twiggy and Genie use these defaults to filter menus and guard every
        order.
      </p>

      {!user ? (
        <div className="mt-8 rounded-2xl bg-[var(--surface)] p-8">
          <p className="text-body text-[var(--ink)]">
            Sign in to customize your city, diet, allergen rules, and order
            budget.
          </p>
          <button
            type="button"
            onClick={() => openAuth("login")}
            className="surface-transition mt-4 rounded-full bg-[var(--ink)] px-5 py-2 text-body font-medium text-white hover:bg-[#223831]"
          >
            Sign in
          </button>
        </div>
      ) : (
        <form onSubmit={handleSave} className="mt-8 space-y-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block">
              <span className="text-sm-ui font-medium text-[var(--ink)]">
                City
              </span>
              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-3 py-2.5 text-body text-[var(--ink)]"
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
                Maximum order budget (₹)
              </span>
              <input
                type="number"
                min={50}
                step={50}
                value={budget}
                onChange={(e) => setBudget(Number(e.target.value))}
                className="tabular mt-1.5 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-3 py-2.5 text-body text-[var(--ink)]"
              />
            </label>
          </div>

          <label className="block">
            <span className="text-sm-ui font-medium text-[var(--ink)]">
              Delivery address
            </span>
            <input
              type="text"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              placeholder="Flat, street, landmark"
              className="mt-1.5 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-3 py-2.5 text-body text-[var(--ink)]"
            />
          </label>

          <label className="block">
            <span className="text-sm-ui font-medium text-[var(--ink)]">
              Diet preference
            </span>
            <select
              value={diet}
              onChange={(e) => setDiet(e.target.value as DietType)}
              className="mt-1.5 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-3 py-2.5 text-body text-[var(--ink)]"
            >
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-vegetarian</option>
            </select>
          </label>

          <fieldset>
            <legend className="text-sm-ui font-medium text-[var(--ink)]">
              Allergens to exclude
            </legend>
            <div className="mt-2.5 flex flex-wrap gap-2">
              {COMMON_ALLERGENS.map((item) => {
                const checked = allergens.includes(item);
                return (
                  <label
                    key={item}
                    className={`surface-transition cursor-pointer rounded-full border px-3.5 py-1.5 text-sm-ui ${
                      checked
                        ? "border-[var(--ink)] bg-[var(--ink)] text-white"
                        : "border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink)]"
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

          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[var(--border)] pt-6">
            <button
              type="submit"
              disabled={saving}
              className="surface-transition rounded-full bg-[var(--accent)] px-6 py-2.5 text-body font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
            >
              {saving ? "Saving..." : "Save preferences"}
            </button>

            <button
              type="button"
              onClick={logout}
              className="surface-transition text-body font-medium text-[var(--ink-muted)] hover:text-[var(--warn)]"
            >
              Sign out
            </button>
          </div>
        </form>
      )}

      {user && (
        <section className="mt-10 border-t border-[var(--border)] pt-8">
          <h2 className="text-heading font-semibold text-[var(--ink)]">
            What Genie remembers
          </h2>
          <p className="mt-1 text-sm-ui text-[var(--ink-muted)]">
            Soft taste hints Genie uses across chats. These never override your
            diet or allergen rules above.
          </p>

          {memoriesLoading ? (
            <p className="mt-4 text-sm-ui text-[var(--ink-muted)]">
              Loading saved preferences...
            </p>
          ) : memories.length === 0 ? (
            <p className="mt-4 text-sm-ui text-[var(--ink-muted)]">
              No saved taste preferences yet. Tell Genie what you love or avoid
              in chat (for example, &ldquo;I hate mushrooms&rdquo;).
            </p>
          ) : (
            <div className="mt-4 flex flex-wrap gap-2">
              {memories.map((pref) => (
                <span
                  key={pref.key}
                  title={
                    pref.status === "candidate"
                      ? `Pending hint (${pref.hits}/2 occurrences)`
                      : `Active preference (${pref.polarity})`
                  }
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm-ui ${
                    pref.polarity === "dislike"
                      ? "border-[var(--warn)]/30 bg-[var(--warn-bg)] text-[var(--warn)]"
                      : "border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink)]"
                  } ${pref.status === "candidate" ? "border-dashed opacity-75" : ""}`}
                >
                  <span>{pref.text}</span>
                  {pref.status === "candidate" && (
                    <span className="text-xs opacity-70">hint</span>
                  )}
                  <button
                    type="button"
                    aria-label={`Remove ${pref.text}`}
                    onClick={() => void handleDeleteMemory(pref.key)}
                    className="rounded-full p-0.5 hover:bg-black/10"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </span>
              ))}
            </div>
          )}

          {orderSummary && orderSummary.order_count > 0 && (
            <div className="mt-6 rounded-xl bg-[var(--surface)] p-4 text-sm-ui text-[var(--ink-muted)]">
              <p className="font-medium text-[var(--ink)]">
                From your last {orderSummary.order_count}{" "}
                {orderSummary.order_count === 1 ? "order" : "orders"}
              </p>
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
                {orderSummary.top_cuisines.length > 0 && (
                  <span>
                    Cuisines: {orderSummary.top_cuisines.join(", ")}
                  </span>
                )}
                {orderSummary.top_dishes.length > 0 && (
                  <span>Favorites: {orderSummary.top_dishes.join(", ")}</span>
                )}
                {orderSummary.avg_spice_level !== null && (
                  <span className="tabular">
                    Avg spice: {orderSummary.avg_spice_level}/5
                  </span>
                )}
              </div>
            </div>
          )}
        </section>
      )}
    </main>
  );
}
