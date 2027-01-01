import { Menu, ShoppingBag, Sparkles, User, X } from "lucide-react";
import { useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { useApp } from "../context/AppContext";
import { formatDietLabel } from "../lib/format";

export function Header() {
  const { user, cart, setCartOpen, setGenieOpen, openAuth } = useApp();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const itemCount = cart?.item_count ?? 0;

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `text-body surface-transition whitespace-nowrap ${
      isActive
        ? "font-semibold text-[var(--ink)]"
        : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
    }`;

  return (
    <header className="sticky top-0 z-40 border-b border-[var(--border)] bg-[var(--bg)]/95 backdrop-blur-sm">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-8">
          <Link to="/" className="brand-wordmark shrink-0">
            twiggy<span className="text-[var(--accent)]">.</span>
          </Link>

          <nav
            aria-label="Primary"
            className="hidden items-center gap-6 md:flex"
          >
            <NavLink to="/" end className={navLinkClass}>
              Discover
            </NavLink>
            <NavLink to="/genie" className={navLinkClass}>
              Genie
            </NavLink>
            <NavLink to="/orders" className={navLinkClass}>
              Orders
            </NavLink>
            <NavLink to="/telemetry" className={navLinkClass}>
              Telemetry
            </NavLink>
          </nav>
        </div>

        <div className="flex items-center gap-2 sm:gap-3">
          <button
            type="button"
            onClick={() => setGenieOpen(true)}
            className="surface-transition hidden items-center gap-1.5 rounded-full bg-[var(--surface)] px-3.5 py-1.5 text-sm-ui font-medium text-[var(--ink)] hover:bg-[#e3e8e2] sm:inline-flex"
          >
            <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" />
            Ask Genie
          </button>

          {user ? (
            <Link
              to="/profile"
              className="surface-transition hidden items-center gap-2 rounded-full px-3 py-1.5 text-sm-ui font-medium text-[var(--ink)] hover:bg-[var(--surface)] md:inline-flex"
            >
              <User className="h-4 w-4 text-[var(--ink-muted)]" />
              <span>{user.city}</span>
              <span className="text-[var(--ink-muted)]">·</span>
              <span className="text-[var(--safe)]">
                {formatDietLabel(user.diet)}
              </span>
            </Link>
          ) : (
            <button
              type="button"
              onClick={() => openAuth("login")}
              className="surface-transition hidden rounded-full px-3 py-1.5 text-sm-ui font-medium text-[var(--ink)] hover:bg-[var(--surface)] md:inline-flex"
            >
              Sign in
            </button>
          )}

          <button
            type="button"
            onClick={() => setCartOpen(true)}
            aria-label={`Open cart, ${itemCount} items`}
            className="surface-transition inline-flex items-center gap-2 rounded-full bg-[var(--ink)] px-3.5 py-1.5 text-sm-ui font-medium text-white hover:bg-[#223831]"
          >
            <ShoppingBag className="h-4 w-4" />
            <span className="tabular">{itemCount}</span>
          </button>

          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-label="Toggle navigation menu"
            className="surface-transition inline-flex h-9 w-9 items-center justify-center rounded-full text-[var(--ink)] hover:bg-[var(--surface)] md:hidden"
          >
            {mobileMenuOpen ? (
              <X className="h-5 w-5" />
            ) : (
              <Menu className="h-5 w-5" />
            )}
          </button>
        </div>
      </div>

      {mobileMenuOpen && (
        <div className="border-t border-[var(--border)] bg-[var(--bg)] px-4 py-4 md:hidden">
          <nav className="flex flex-col gap-3">
            <NavLink
              to="/"
              end
              onClick={() => setMobileMenuOpen(false)}
              className={navLinkClass}
            >
              Discover
            </NavLink>
            <NavLink
              to="/genie"
              onClick={() => setMobileMenuOpen(false)}
              className={navLinkClass}
            >
              Genie
            </NavLink>
            <NavLink
              to="/orders"
              onClick={() => setMobileMenuOpen(false)}
              className={navLinkClass}
            >
              Orders
            </NavLink>
            <NavLink
              to="/telemetry"
              onClick={() => setMobileMenuOpen(false)}
              className={navLinkClass}
            >
              Telemetry
            </NavLink>
            <div className="my-1 border-t border-[var(--border)]" />
            {user ? (
              <Link
                to="/profile"
                onClick={() => setMobileMenuOpen(false)}
                className="text-body text-[var(--ink)]"
              >
                Profile ({user.city} · {formatDietLabel(user.diet)})
              </Link>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false);
                  openAuth("login");
                }}
                className="w-fit text-body font-medium text-[var(--accent)]"
              >
                Sign in or create account
              </button>
            )}
          </nav>
        </div>
      )}
    </header>
  );
}
