import { ArrowRight, Minus, Plus, Search, Sparkles } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useApp } from "../context/AppContext";
import { api } from "../lib/api";
import {
  CITIES,
  CUISINES,
  cuisineImage,
  formatDietLabel,
  formatPriceBand,
  formatRupees,
  formatSpice,
} from "../lib/format";
import type { DishSearchOut, RestaurantOut } from "../lib/types";

type SearchTab = "restaurants" | "dishes";

export function DiscoverPage() {
  const { user, cart, addToCart, updateCartQuantity, openGenieWithPrompt } =
    useApp();

  const [tab, setTab] = useState<SearchTab>("dishes");
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [city, setCity] = useState<string>("");
  const [cuisine, setCuisine] = useState<string>("");
  const [openOnly, setOpenOnly] = useState(true);

  // Restaurant-specific filters
  const [restaurantSort, setRestaurantSort] = useState<
    "rating" | "eta" | "price_band"
  >("rating");
  const [minRating, setMinRating] = useState<string>("");

  // Dish-specific filters
  const [dishSort, setDishSort] = useState<"rating" | "eta" | "price">(
    "rating",
  );
  const [diet, setDiet] = useState("");
  const [jainOnly, setJainOnly] = useState(false);
  const [safeOnly, setSafeOnly] = useState(false);
  const [maxSpice, setMaxSpice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");

  const [restaurants, setRestaurants] = useState<RestaurantOut[]>([]);
  const [restaurantTotal, setRestaurantTotal] = useState(0);
  const [restaurantOffset, setRestaurantOffset] = useState(0);

  const [dishes, setDishes] = useState<DishSearchOut[]>([]);
  const [dishTotal, setDishTotal] = useState(0);
  const [dishOffset, setDishOffset] = useState(0);

  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const hasInitializedCity = useRef(false);
  const limit = 12;

  useEffect(() => {
    if (user?.city && !hasInitializedCity.current) {
      hasInitializedCity.current = true;
      setCity(user.city);
    }
  }, [user?.city]);

  useEffect(() => {
    const id = window.setTimeout(() => {
      setDebouncedQuery(query.trim());
      setRestaurantOffset(0);
      setDishOffset(0);
    }, 250);
    return () => window.clearTimeout(id);
  }, [query]);

  useEffect(() => {
    let active = true;
    async function loadInitial() {
      setLoading(true);
      setError(null);
      try {
        const res = await api.search({
          query: debouncedQuery || undefined,
          city: city || undefined,
          cuisine: cuisine || undefined,
          diet: diet || undefined,
          jain_only: jainOnly,
          max_spice: maxSpice ? Number(maxSpice) : undefined,
          max_price: maxPrice ? Number(maxPrice) : undefined,
          min_rating: minRating ? Number(minRating) : undefined,
          open_only: openOnly,
          safe_only: safeOnly,
          restaurant_sort: restaurantSort,
          dish_sort: dishSort,
          restaurant_limit: limit,
          restaurant_offset: 0,
          dish_limit: limit,
          dish_offset: 0,
        });
        if (!active) return;
        setRestaurants(res.restaurants.restaurants);
        setRestaurantTotal(res.restaurants.total);
        setRestaurantOffset(0);
        setDishes(res.dishes.dishes);
        setDishTotal(res.dishes.total);
        setDishOffset(0);
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof Error
            ? err.message
            : "Could not load search results. Make sure the backend server is running.",
        );
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadInitial();
    return () => {
      active = false;
    };
  }, [
    debouncedQuery,
    city,
    cuisine,
    diet,
    jainOnly,
    maxSpice,
    maxPrice,
    minRating,
    openOnly,
    safeOnly,
    restaurantSort,
    dishSort,
  ]);

  const handleLoadMoreRestaurants = async () => {
    const nextOffset = restaurantOffset + limit;
    setLoadingMore(true);
    try {
      const res = await api.listRestaurants({
        city: city || undefined,
        cuisine: cuisine || undefined,
        query: debouncedQuery || undefined,
        sort_by: restaurantSort,
        open_only: openOnly,
        min_rating: minRating ? Number(minRating) : undefined,
        limit,
        offset: nextOffset,
      });
      setRestaurants((prev) => [...prev, ...res.restaurants]);
      setRestaurantTotal(res.total);
      setRestaurantOffset(nextOffset);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load more kitchens.",
      );
    } finally {
      setLoadingMore(false);
    }
  };

  const handleLoadMoreDishes = async () => {
    const nextOffset = dishOffset + limit;
    setLoadingMore(true);
    try {
      const res = await api.searchDishes({
        city: city || undefined,
        cuisine: cuisine || undefined,
        query: debouncedQuery || undefined,
        diet: diet || undefined,
        jain_only: jainOnly,
        max_spice: maxSpice ? Number(maxSpice) : undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        open_only: openOnly,
        safe_only: safeOnly,
        sort_by: dishSort,
        limit,
        offset: nextOffset,
      });
      setDishes((prev) => [...prev, ...res.dishes]);
      setDishTotal(res.total);
      setDishOffset(nextOffset);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load more dishes.",
      );
    } finally {
      setLoadingMore(false);
    }
  };

  const handleResetFilters = () => {
    setQuery("");
    setDebouncedQuery("");
    setCity("");
    setCuisine("");
    setOpenOnly(true);
    setRestaurantSort("rating");
    setMinRating("");
    setDishSort("rating");
    setDiet("");
    setJainOnly(false);
    setSafeOnly(false);
    setMaxSpice("");
    setMaxPrice("");
  };

  const cartQty = (dishId: string) => {
    const found = cart?.items.find((item) => item.dish_id === dishId);
    return found ? found.quantity : 0;
  };

  const dishGroups = useMemo(() => {
    const byRestaurant = new Map<
      string,
      {
        restaurant_id: string;
        restaurant_name: string;
        restaurant_cuisine: string;
        restaurant_city: string;
        restaurant_rating: number;
        restaurant_is_open: boolean;
        min_eta: number;
        safe_count: number;
        dishes: DishSearchOut[];
      }
    >();

    for (const dish of dishes) {
      const existing = byRestaurant.get(dish.restaurant_id);
      if (existing) {
        existing.dishes.push(dish);
        existing.min_eta = Math.min(existing.min_eta, dish.eta_minutes);
        if (dish.safe) existing.safe_count += 1;
      } else {
        byRestaurant.set(dish.restaurant_id, {
          restaurant_id: dish.restaurant_id,
          restaurant_name: dish.restaurant_name,
          restaurant_cuisine: dish.restaurant_cuisine,
          restaurant_city: dish.restaurant_city,
          restaurant_rating: dish.restaurant_rating,
          restaurant_is_open: dish.restaurant_is_open,
          min_eta: dish.eta_minutes,
          safe_count: dish.safe ? 1 : 0,
          dishes: [dish],
        });
      }
    }

    const groups = Array.from(byRestaurant.values());
    for (const group of groups) {
      group.dishes.sort((a, b) => Number(b.safe) - Number(a.safe));
    }
    groups.sort((a, b) => {
      const aHasSafe = a.safe_count > 0 ? 1 : 0;
      const bHasSafe = b.safe_count > 0 ? 1 : 0;
      if (aHasSafe !== bHasSafe) return bHasSafe - aHasSafe;
      return 0;
    });
    return groups;
  }, [dishes]);

  const activeDishFilterCount = [
    Boolean(diet),
    jainOnly,
    safeOnly,
    Boolean(maxSpice),
    Boolean(maxPrice),
  ].filter(Boolean).length;

  const hasFilters = Boolean(
    debouncedQuery ||
      city ||
      cuisine ||
      minRating ||
      !openOnly ||
      activeDishFilterCount > 0,
  );

  return (
    <main className="mx-auto max-w-6xl px-4 pt-8 pb-20 sm:px-6 sm:pt-12">
      <section className="max-w-3xl">
        <h1 className="page-title">Fresh food, filtered for you.</h1>
        <p className="mt-3 max-w-[60ch] text-body text-[var(--ink-muted)]">
          Search dishes or kitchens across six cities with automatic diet and
          allergen checks, or ask Genie to put together your next meal.
        </p>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            setDebouncedQuery(query.trim());
          }}
          className="mt-6 flex flex-col gap-2.5 sm:flex-row sm:items-center"
        >
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-4 h-4 w-4 -translate-y-1/2 text-[var(--ink-muted)]" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search dishes or restaurants"
              className="w-full rounded-full border border-[var(--border)] bg-[var(--surface-elevated)] py-3 pr-4 pl-11 text-body text-[var(--ink)] placeholder:text-[var(--ink-muted)]"
            />
          </div>
          <button
            type="button"
            onClick={() =>
              openGenieWithPrompt(
                query.trim()
                  ? `Find the best safe ${query.trim()} options for me`
                  : "Suggest a safe dinner for me under my budget",
              )
            }
            className="surface-transition inline-flex items-center justify-center gap-2 rounded-full bg-[var(--accent)] px-5 py-3 text-body font-semibold text-white hover:bg-[var(--accent-hover)]"
          >
            <Sparkles className="h-4 w-4" />
            Ask Genie
          </button>
        </form>

        {/* Dishes | Restaurants segmented switch */}
        <div
          role="tablist"
          aria-label="Result type"
          className="mt-6 inline-grid grid-cols-2 rounded-full bg-[var(--surface)] p-1"
        >
          <button
            type="button"
            role="tab"
            aria-selected={tab === "dishes"}
            onClick={() => setTab("dishes")}
            className={`surface-transition rounded-full px-5 py-2 text-sm-ui font-medium ${
              tab === "dishes"
                ? "bg-[var(--surface-elevated)] text-[var(--ink)] shadow-xs"
                : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
            }`}
          >
            Dishes{" "}
            <span className="tabular text-[var(--ink-muted)]">
              ({dishTotal})
            </span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "restaurants"}
            onClick={() => setTab("restaurants")}
            className={`surface-transition rounded-full px-5 py-2 text-sm-ui font-medium ${
              tab === "restaurants"
                ? "bg-[var(--surface-elevated)] text-[var(--ink)] shadow-xs"
                : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
            }`}
          >
            Restaurants{" "}
            <span className="tabular text-[var(--ink-muted)]">
              ({restaurantTotal})
            </span>
          </button>
        </div>
      </section>

      {/* Filter bar */}
      <section
        aria-label="Search filters"
        className="mt-8 border-b border-[var(--border)] pb-4"
      >
        <div
          role="tablist"
          aria-label="Cuisine filter"
          className="no-scrollbar flex items-center gap-5 overflow-x-auto pb-3"
        >
          <button
            type="button"
            role="tab"
            aria-selected={cuisine === ""}
            onClick={() => setCuisine("")}
            className={`surface-transition shrink-0 border-b-2 pb-1.5 text-body ${
              cuisine === ""
                ? "border-[var(--ink)] font-semibold text-[var(--ink)]"
                : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
            }`}
          >
            All cuisines
          </button>
          {CUISINES.map((item) => (
            <button
              key={item}
              type="button"
              role="tab"
              aria-selected={cuisine === item}
              onClick={() => setCuisine(item)}
              className={`surface-transition shrink-0 border-b-2 pb-1.5 text-body ${
                cuisine === item
                  ? "border-[var(--ink)] font-semibold text-[var(--ink)]"
                  : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
              }`}
            >
              {item}
            </button>
          ))}
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-sm-ui text-[var(--ink-muted)]">
              <span>City</span>
              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-2.5 py-1.5 text-sm-ui font-medium text-[var(--ink)]"
              >
                <option value="">All cities</option>
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </label>

            {tab === "restaurants" ? (
              <>
                <label className="flex items-center gap-2 text-sm-ui text-[var(--ink-muted)]">
                  <span>Sort</span>
                  <select
                    value={restaurantSort}
                    onChange={(e) =>
                      setRestaurantSort(
                        e.target.value as "rating" | "eta" | "price_band",
                      )
                    }
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-2.5 py-1.5 text-sm-ui font-medium text-[var(--ink)]"
                  >
                    <option value="rating">Highest rated</option>
                    <option value="eta">Fastest delivery</option>
                    <option value="price_band">Price low to high</option>
                  </select>
                </label>

                <label className="flex items-center gap-2 text-sm-ui text-[var(--ink-muted)]">
                  <span>Rating</span>
                  <select
                    value={minRating}
                    onChange={(e) => setMinRating(e.target.value)}
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-2.5 py-1.5 text-sm-ui font-medium text-[var(--ink)]"
                  >
                    <option value="">Any</option>
                    <option value="4">4.0+</option>
                    <option value="4.5">4.5+</option>
                  </select>
                </label>
              </>
            ) : (
              <>
                <label className="flex items-center gap-2 text-sm-ui text-[var(--ink-muted)]">
                  <span>Sort</span>
                  <select
                    value={dishSort}
                    onChange={(e) =>
                      setDishSort(e.target.value as "rating" | "eta" | "price")
                    }
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-2.5 py-1.5 text-sm-ui font-medium text-[var(--ink)]"
                  >
                    <option value="rating">Highest rated</option>
                    <option value="price">Lowest price</option>
                    <option value="eta">Fastest delivery</option>
                  </select>
                </label>

                <select
                  aria-label="Filter by diet"
                  value={diet}
                  onChange={(e) => setDiet(e.target.value)}
                  className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-2.5 py-1.5 text-sm-ui font-medium text-[var(--ink)]"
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
                  className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-2.5 py-1.5 text-sm-ui font-medium text-[var(--ink)]"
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
                  aria-label="Maximum dish price in rupees"
                  className="tabular w-24 rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] px-2.5 py-1.5 text-sm-ui text-[var(--ink)]"
                />

                <label className="inline-flex cursor-pointer items-center gap-1.5 text-sm-ui text-[var(--ink)]">
                  <input
                    type="checkbox"
                    checked={jainOnly}
                    onChange={(e) => setJainOnly(e.target.checked)}
                    className="h-4 w-4 accent-[var(--ink)]"
                  />
                  Jain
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
              </>
            )}

            <label className="inline-flex cursor-pointer items-center gap-2 text-sm-ui text-[var(--ink)]">
              <input
                type="checkbox"
                checked={openOnly}
                onChange={(e) => setOpenOnly(e.target.checked)}
                className="h-4 w-4 accent-[var(--ink)]"
              />
              Open now
            </label>
          </div>

          <div className="flex items-center gap-3">
            {tab === "restaurants" && activeDishFilterCount > 0 && (
              <span className="text-sm-ui text-[var(--ink-muted)]">
                {activeDishFilterCount} dish{" "}
                {activeDishFilterCount === 1 ? "filter" : "filters"} active
              </span>
            )}
            {hasFilters && (
              <button
                type="button"
                onClick={handleResetFilters}
                className="text-sm-ui font-medium text-[var(--accent)] hover:underline"
              >
                Reset filters
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Results */}
      <section className="mt-8">
        {error ? (
          <div className="rounded-2xl bg-[var(--warn-bg)] p-6 text-body text-[var(--warn)]">
            {error}
          </div>
        ) : loading ? (
          <div className="grid gap-x-6 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, idx) => (
              <div key={idx} className="space-y-3">
                <div className="aspect-[3/2] w-full rounded-xl bg-[var(--surface)]" />
                <div className="h-5 w-2/3 rounded bg-[var(--surface)]" />
                <div className="h-4 w-1/2 rounded bg-[var(--surface)]" />
              </div>
            ))}
          </div>
        ) : tab === "restaurants" ? (
          restaurants.length === 0 ? (
            <div className="py-16 text-center">
              <h2 className="text-heading font-semibold">No kitchens found</h2>
              <p className="mt-2 text-body text-[var(--ink-muted)]">
                Try clearing a filter or switching to the Dishes tab.
              </p>
              <button
                type="button"
                onClick={handleResetFilters}
                className="surface-transition mt-5 rounded-full bg-[var(--surface)] px-5 py-2 text-body font-medium text-[var(--ink)] hover:bg-[#e1e6e0]"
              >
                Show all kitchens
              </button>
            </div>
          ) : (
            <>
              <div className="grid gap-x-6 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
                {restaurants.map((rest) => (
                  <Link
                    key={rest.id}
                    to={`/restaurants/${rest.id}`}
                    className="group block"
                  >
                    <div className="aspect-[3/2] w-full overflow-hidden rounded-xl bg-[var(--surface)]">
                      <img
                        src={cuisineImage(rest.cuisine)}
                        alt={`${rest.cuisine} dishes from ${rest.name}`}
                        loading="lazy"
                        className="card-image-zoom h-full w-full object-cover"
                      />
                    </div>
                    <div className="mt-3 flex items-baseline justify-between gap-3">
                      <h2 className="text-heading font-semibold text-[var(--ink)] group-hover:text-[var(--accent)]">
                        {rest.name}
                      </h2>
                      <span className="tabular shrink-0 text-sm-ui font-semibold text-[var(--ink)]">
                        {rest.rating.toFixed(1)}
                      </span>
                    </div>
                    <p className="mt-0.5 text-sm-ui text-[var(--ink-muted)]">
                      {rest.cuisine} · {rest.city}
                    </p>
                    <p className="tabular mt-1 text-sm-ui text-[var(--ink-muted)]">
                      {rest.eta_minutes} min · {formatPriceBand(rest.price_band)}
                      {rest.distance_km !== null
                        ? ` · ${rest.distance_km.toFixed(1)} km`
                        : ""}
                      {!rest.is_open ? " · Closed" : ""}
                    </p>
                  </Link>
                ))}
              </div>

              {restaurants.length < restaurantTotal && (
                <div className="mt-12 flex justify-center">
                  <button
                    type="button"
                    disabled={loadingMore}
                    onClick={() => void handleLoadMoreRestaurants()}
                    className="surface-transition inline-flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--surface-elevated)] px-6 py-2.5 text-body font-medium text-[var(--ink)] hover:border-[var(--ink)] disabled:opacity-60"
                  >
                    {loadingMore ? "Loading..." : "Load more kitchens"}
                    <ArrowRight className="h-4 w-4" />
                  </button>
                </div>
              )}
            </>
          )
        ) : dishes.length === 0 ? (
          <div className="py-16 text-center">
            <h2 className="text-heading font-semibold">No dishes found</h2>
            <p className="mt-2 text-body text-[var(--ink-muted)]">
              Try loosening a dietary, price, or spice filter.
            </p>
            <button
              type="button"
              onClick={handleResetFilters}
              className="surface-transition mt-5 rounded-full bg-[var(--surface)] px-5 py-2 text-body font-medium text-[var(--ink)] hover:bg-[#e1e6e0]"
            >
              Show all dishes
            </button>
          </div>
        ) : (
          <>
            <div className="space-y-6">
              {dishGroups.map((group) => (
                <article
                  key={group.restaurant_id}
                  className="fade-up overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface-elevated)]"
                >
                  {/* Kitchen chapter header */}
                  <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--border)] bg-[var(--surface)]/55 px-5 py-4 sm:px-6">
                    <Link
                      to={`/restaurants/${group.restaurant_id}`}
                      className="group flex min-w-0 items-center gap-4"
                    >
                      <div className="h-14 w-20 shrink-0 overflow-hidden rounded-xl bg-[var(--surface)]">
                        <img
                          src={cuisineImage(group.restaurant_cuisine)}
                          alt={group.restaurant_name}
                          loading="lazy"
                          className="card-image-zoom h-full w-full object-cover"
                        />
                      </div>
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <h2 className="truncate text-heading font-semibold text-[var(--ink)] group-hover:text-[var(--accent)]">
                            {group.restaurant_name}
                          </h2>
                          <span className="tabular rounded-full bg-[var(--surface-elevated)] px-2 py-0.5 text-xs font-semibold text-[var(--ink)] ring-1 ring-[var(--border)]">
                            ★ {group.restaurant_rating.toFixed(1)}
                          </span>
                          {!group.restaurant_is_open && (
                            <span className="rounded-full bg-[var(--warn-bg)] px-2 py-0.5 text-xs font-medium text-[var(--warn)]">
                              Closed
                            </span>
                          )}
                        </div>
                        <p className="tabular mt-0.5 text-sm-ui text-[var(--ink-muted)]">
                          {group.restaurant_cuisine} · {group.restaurant_city} ·
                          from {group.min_eta} min ·{" "}
                          {group.dishes.length}{" "}
                          {group.dishes.length === 1 ? "dish" : "dishes"}
                        </p>
                      </div>
                    </Link>

                    <Link
                      to={`/restaurants/${group.restaurant_id}`}
                      className="surface-transition inline-flex shrink-0 items-center gap-1 rounded-full px-3 py-1.5 text-sm-ui font-medium text-[var(--ink-muted)] hover:bg-[var(--surface-elevated)] hover:text-[var(--ink)]"
                    >
                      Full menu
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </header>

                  {/* Tasting-menu dish ledger */}
                  <ul className="divide-y divide-[var(--border)]/70 px-5 sm:px-6">
                    {group.dishes.map((dish) => {
                      const qty = cartQty(dish.id);
                      const hasConflict =
                        !dish.safe || dish.allergen_conflicts.length > 0;
                      const dotColor =
                        dish.veg_type === "veg"
                          ? "bg-[var(--safe)]"
                          : dish.veg_type === "egg"
                            ? "bg-amber-500"
                            : "bg-[var(--warn)]";

                      return (
                        <li
                          key={dish.id}
                          className={`flex items-center justify-between gap-4 py-4 sm:gap-6 ${
                            hasConflict ? "opacity-75" : ""
                          }`}
                        >
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span
                                aria-label={formatDietLabel(dish.veg_type)}
                                title={formatDietLabel(dish.veg_type)}
                                className={`h-2 w-2 shrink-0 rounded-full ${dotColor}`}
                              />
                              <h3 className="text-body font-semibold text-[var(--ink)]">
                                {dish.name}
                              </h3>
                              <span className="tabular text-body font-semibold text-[var(--ink)]">
                                {formatRupees(dish.price)}
                              </span>
                            </div>

                            <p className="mt-1 pl-4 text-sm-ui text-[var(--ink-muted)]">
                              {formatDietLabel(dish.veg_type)}
                              {dish.jain_friendly ? " · Jain friendly" : ""} ·{" "}
                              {formatSpice(dish.spice_level)} ·{" "}
                              <span className="tabular">
                                ★ {dish.rating.toFixed(1)}
                              </span>{" "}
                              ·{" "}
                              <span className="tabular">
                                {dish.eta_minutes} min
                              </span>
                            </p>

                            {dish.allergens.length > 0 && !hasConflict && (
                              <p className="mt-0.5 pl-4 text-xs text-[var(--ink-muted)]">
                                Contains {dish.allergens.join(", ")}
                              </p>
                            )}

                            {hasConflict && (
                              <p className="mt-1 pl-4 text-sm-ui font-medium text-[var(--warn)]">
                                {dish.allergen_conflicts.length > 0
                                  ? `Allergen conflict: ${dish.allergen_conflicts.join(", ")}`
                                  : !dish.diet_ok
                                    ? "Outside your saved diet preference"
                                    : "Flagged against your dietary profile"}
                              </p>
                            )}
                          </div>

                          <div className="shrink-0">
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
                                  <Minus className="h-3.5 w-3.5" />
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
                                  <Plus className="h-3.5 w-3.5" />
                                </button>
                              </div>
                            ) : (
                              <button
                                type="button"
                                disabled={
                                  hasConflict || !dish.restaurant_is_open
                                }
                                title={
                                  !dish.restaurant_is_open
                                    ? "Restaurant is currently closed"
                                    : hasConflict
                                      ? "Blocked by your dietary or allergen preferences"
                                      : `Add ${dish.name} to cart`
                                }
                                onClick={() => void addToCart(dish.id, 1)}
                                className="surface-transition inline-flex items-center gap-1 rounded-full bg-[var(--ink)] px-4 py-1.5 text-sm-ui font-semibold text-white hover:bg-[var(--accent)] disabled:cursor-not-allowed disabled:bg-[var(--surface)] disabled:text-[var(--ink-muted)]"
                              >
                                {dish.restaurant_is_open && !hasConflict && (
                                  <Plus className="h-3.5 w-3.5" />
                                )}
                                {!dish.restaurant_is_open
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
                </article>
              ))}
            </div>

            {dishes.length < dishTotal && (
              <div className="mt-10 flex justify-center">
                <button
                  type="button"
                  disabled={loadingMore}
                  onClick={() => void handleLoadMoreDishes()}
                  className="surface-transition inline-flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--surface-elevated)] px-6 py-2.5 text-body font-medium text-[var(--ink)] hover:border-[var(--ink)] disabled:opacity-60"
                >
                  {loadingMore ? "Loading..." : "Load more dishes"}
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            )}
          </>
        )}
      </section>
    </main>
  );
}
