import { ArrowLeft, Minus, Plus, Search, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApp } from "../context/AppContext";
import { api } from "../lib/api";
import {
  cuisineImage,
  formatDietLabel,
  formatPriceBand,
  formatRupees,
  formatSpice,
} from "../lib/format";
import type { DishOut, MenuResponse } from "../lib/types";

export function RestaurantPage() {
  const { id } = useParams<{ id: string }>();
  const { cart, addToCart, updateCartQuantity, openGenieWithPrompt } = useApp();

  const [menu, setMenu] = useState<MenuResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [diet, setDiet] = useState("");
  const [jainOnly, setJainOnly] = useState(false);
  const [safeOnly, setSafeOnly] = useState(false);
  const [maxSpice, setMaxSpice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedQuery(query.trim()), 250);
    return () => window.clearTimeout(t);
  }, [query]);

  useEffect(() => {
    if (!id) return;
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await api.getMenu(id!, {
          diet: diet || undefined,
          jain_only: jainOnly,
          safe_only: safeOnly,
          max_spice: maxSpice ? Number(maxSpice) : undefined,
          max_price: maxPrice ? Number(maxPrice) : undefined,
          query: debouncedQuery || undefined,
        });
        if (!active) return;
        setMenu(res);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Could not load menu.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [id, diet, jainOnly, safeOnly, maxSpice, maxPrice, debouncedQuery]);

  const cartQty = (dishId: string) => {
    const found = cart?.items.find((item) => item.dish_id === dishId);
    return found ? found.quantity : 0;
  };

  if (error) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-12 sm:px-6">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-sm-ui font-medium text-[var(--ink-muted)] hover:text-[var(--ink)]"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to kitchens
        </Link>
        <p className="mt-6 rounded-xl bg-[var(--warn-bg)] p-5 text-body text-[var(--warn)]">
          {error}
        </p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-5xl px-4 pt-8 pb-20 sm:px-6">
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-sm-ui font-medium text-[var(--ink-muted)] hover:text-[var(--ink)]"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to kitchens
      </Link>

      {menu ? (
        <>
          <section className="mt-6 grid gap-6 border-b border-[var(--border)] pb-8 md:grid-cols-[1.2fr_1fr] md:items-end">
            <div>
              <h1 className="page-title">{menu.restaurant.name}</h1>
              <p className="mt-3 text-body text-[var(--ink-muted)]">
                {menu.restaurant.cuisine} · {menu.restaurant.city} ·{" "}
                {menu.restaurant.open_hours}
                {!menu.restaurant.is_open ? " · Closed" : ""}
              </p>
              <p className="tabular mt-1.5 text-body font-medium text-[var(--ink)]">
                Rating {menu.restaurant.rating.toFixed(1)} ·{" "}
                {menu.restaurant.eta_minutes} min ·{" "}
                {formatPriceBand(menu.restaurant.price_band)}
                {menu.distance_km !== null
                  ? ` · ${menu.distance_km.toFixed(1)} km`
                  : ""}
              </p>
              <button
                type="button"
                onClick={() =>
                  openGenieWithPrompt(
                    `Recommend the best safe dishes from ${menu.restaurant.name}`,
                  )
                }
                className="surface-transition mt-5 inline-flex items-center gap-2 rounded-full bg-[var(--surface)] px-4 py-2 text-sm-ui font-medium text-[var(--ink)] hover:bg-[#e1e6e0]"
              >
                <Sparkles className="h-4 w-4 text-[var(--accent)]" />
                Ask Genie about this menu
              </button>
            </div>
            <div className="aspect-[3/2] w-full overflow-hidden rounded-2xl bg-[var(--surface)]">
              <img
                src={cuisineImage(menu.restaurant.cuisine)}
                alt={`${menu.restaurant.cuisine} spread`}
                className="h-full w-full object-cover"
              />
            </div>
          </section>

          {/* Menu filter strip */}
          <section
            aria-label="Menu filters"
            className="mt-6 flex flex-wrap items-center gap-3 border-b border-[var(--border)] pb-5"
          >
            <div className="relative min-w-[200px] flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[var(--ink-muted)]" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search dishes"
                className="w-full rounded-full border border-[var(--border)] bg-[var(--surface-elevated)] py-2 pr-4 pl-10 text-sm-ui text-[var(--ink)]"
              />
            </div>

            <select
              aria-label="Filter by diet"
              value={diet}
              onChange={(e) => setDiet(e.target.value)}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-3 py-2 text-sm-ui text-[var(--ink)]"
            >
              <option value="">All diets</option>
              <option value="veg">Veg</option>
              <option value="egg">Egg</option>
              <option value="nonveg">Non-veg</option>
            </select>

            <select
              aria-label="Max spice level"
              value={maxSpice}
              onChange={(e) => setMaxSpice(e.target.value)}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-3 py-2 text-sm-ui text-[var(--ink)]"
            >
              <option value="">Any spice</option>
              <option value="1">Mild (1)</option>
              <option value="2">Light (2)</option>
              <option value="3">Medium (3)</option>
              <option value="4">Hot (4)</option>
            </select>

            <input
              type="number"
              min={50}
              step={50}
              value={maxPrice}
              onChange={(e) => setMaxPrice(e.target.value)}
              placeholder="Max ₹"
              aria-label="Maximum price in rupees"
              className="tabular w-24 rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-3 py-2 text-sm-ui text-[var(--ink)]"
            />

            <label className="inline-flex cursor-pointer items-center gap-1.5 text-sm-ui text-[var(--ink)]">
              <input
                type="checkbox"
                checked={jainOnly}
                onChange={(e) => setJainOnly(e.target.checked)}
                className="h-4 w-4 accent-[var(--ink)]"
              />
              Jain only
            </label>

            <label className="inline-flex cursor-pointer items-center gap-1.5 text-sm-ui text-[var(--ink)]">
              <input
                type="checkbox"
                checked={safeOnly}
                onChange={(e) => setSafeOnly(e.target.checked)}
                className="h-4 w-4 accent-[var(--safe)]"
              />
              Safe for me
            </label>
          </section>

          <section className="mt-4">
            {loading ? (
              <div className="space-y-4 py-6">
                {Array.from({ length: 5 }).map((_, i) => (
                  <div
                    key={i}
                    className="h-20 w-full rounded-xl bg-[var(--surface)]"
                  />
                ))}
              </div>
            ) : menu.dishes.length === 0 ? (
              <p className="py-12 text-center text-body text-[var(--ink-muted)]">
                No dishes match those filters.
              </p>
            ) : (
              <ul className="divide-y divide-[var(--border)]">
                {menu.dishes.map((dish: DishOut) => {
                  const qty = cartQty(dish.id);
                  const hasConflict =
                    !dish.safe || dish.allergen_conflicts.length > 0;
                  return (
                    <li
                      key={dish.id}
                      className="flex items-start justify-between gap-6 py-5"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
                          <h2 className="text-heading font-semibold text-[var(--ink)]">
                            {dish.name}
                          </h2>
                          <span className="tabular text-body font-medium text-[var(--ink)]">
                            {formatRupees(dish.price)}
                          </span>
                        </div>
                        <p className="mt-1 text-sm-ui text-[var(--ink-muted)]">
                          {formatDietLabel(dish.veg_type)}
                          {dish.jain_friendly ? " · Jain friendly" : ""} ·{" "}
                          {formatSpice(dish.spice_level)} · Rating{" "}
                          <span className="tabular">
                            {dish.rating.toFixed(1)}
                          </span>{" "}
                          · <span className="tabular">{dish.prep_minutes}</span>{" "}
                          min prep
                        </p>
                        {dish.allergens.length > 0 && (
                          <p className="mt-1 text-sm-ui text-[var(--ink-muted)]">
                            Contains {dish.allergens.join(", ")}
                          </p>
                        )}
                        {hasConflict && (
                          <p className="mt-1.5 text-sm-ui font-medium text-[var(--warn)]">
                            {dish.allergen_conflicts.length > 0
                              ? `Allergen conflict: ${dish.allergen_conflicts.join(", ")}`
                              : !dish.diet_ok
                                ? "Outside your saved diet preference"
                                : "Flagged against your dietary profile"}
                          </p>
                        )}
                      </div>

                      <div className="shrink-0 pt-1">
                        {qty > 0 ? (
                          <div className="inline-flex items-center rounded-full border border-[var(--ink)] bg-[var(--surface-elevated)]">
                            <button
                              type="button"
                              aria-label={`Remove one ${dish.name}`}
                              onClick={() =>
                                void updateCartQuantity(dish.id, qty - 1)
                              }
                              className="p-2 text-[var(--ink)] hover:text-[var(--accent)]"
                            >
                              <Minus className="h-4 w-4" />
                            </button>
                            <span className="tabular min-w-[1.5rem] text-center text-sm-ui font-semibold">
                              {qty}
                            </span>
                            <button
                              type="button"
                              aria-label={`Add one more ${dish.name}`}
                              onClick={() =>
                                void updateCartQuantity(dish.id, qty + 1)
                              }
                              className="p-2 text-[var(--ink)] hover:text-[var(--accent)]"
                            >
                              <Plus className="h-4 w-4" />
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            disabled={hasConflict || !menu.restaurant.is_open}
                            title={
                              !menu.restaurant.is_open
                                ? "Restaurant is currently closed"
                                : hasConflict
                                  ? "Blocked by your dietary or allergen preferences"
                                  : `Add ${dish.name} to cart`
                            }
                            onClick={() => void addToCart(dish.id, 1)}
                            className="surface-transition inline-flex items-center gap-1.5 rounded-full bg-[var(--ink)] px-4 py-2 text-sm-ui font-semibold text-white hover:bg-[var(--accent)] disabled:cursor-not-allowed disabled:bg-[var(--surface)] disabled:text-[var(--ink-muted)]"
                          >
                            {menu.restaurant.is_open && !hasConflict && (
                              <Plus className="h-4 w-4" />
                            )}
                            {!menu.restaurant.is_open
                              ? "Closed"
                              : hasConflict
                                ? "Unsafe"
                                : "Add"}
                          </button>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </>
      ) : (
        <div className="mt-8 space-y-4">
          <div className="h-10 w-1/2 rounded bg-[var(--surface)]" />
          <div className="h-48 w-full rounded-2xl bg-[var(--surface)]" />
        </div>
      )}
    </main>
  );
}
