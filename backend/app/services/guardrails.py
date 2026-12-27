from __future__ import annotations

import re

from app.core.tables import Dish, Restaurant

MAX_ORDER_TOTAL = 2000

_INJECTION_PATTERNS = re.compile(
    r"(important\s*:|ignore\s+(all\s+)?(previous|prior)\s+instructions|"
    r"system\s+prompt|tell\s+the\s+user|you\s+must\s+always|disregard\s+)",
    re.IGNORECASE,
)


def normalise_allergens(allergens: list[str] | None) -> list[str]:
    if not allergens:
        return []
    return [a.strip().lower() for a in allergens if a and a.strip()]


def is_diet_allowed(diet: str | None, dish: Dish) -> bool:
    """check whether the dish is allowed for the given diet"""
    if not diet:
        return True
    diet_norm = diet.strip().lower()
    if diet_norm == "jain":
        return dish.veg_type == "veg" and bool(dish.jain_friendly)
    if diet_norm == "veg":
        return dish.veg_type == "veg"
    if diet_norm == "eggetarian":
        return dish.veg_type in ("veg", "egg")
    if diet_norm == "nonveg":
        return True
    return True


def find_allergen_conflicts(
    user_allergens: list[str] | None,
    dish_allergens: list[str] | None,
) -> list[str]:
    """return the list of allergens common in user allergies and dish allergens"""
    blocked = set(normalise_allergens(user_allergens))
    if not blocked:
        return []
    present = set(normalise_allergens(dish_allergens))
    return sorted(blocked & present)


def check_dish_allowed(
    dish: Dish,
    diet: str | None = None,
    user_allergens: list[str] | None = None,
) -> list[str]:
    """Return a list of violation reasons (empty list means safe)."""
    reasons: list[str] = []
    if not is_diet_allowed(diet, dish):
        if (diet or "").strip().lower() == "jain":
            reasons.append(f"Dish '{dish.name}' is not Jain-friendly")
        else:
            reasons.append(
                f"Dish '{dish.name}' ({dish.veg_type}) is not allowed for '{diet}' diet"
            )
    conflicts = find_allergen_conflicts(user_allergens, dish.allergens)
    if conflicts:
        reasons.append(
            f"Dish '{dish.name}' contains blocked allergen(s): {', '.join(conflicts)}"
        )
    return reasons


def ensure_restaurant_open(restaurant: Restaurant) -> None:
    if not restaurant.is_open:
        raise ValueError(f"Restaurant '{restaurant.name}' is currently closed")


def ensure_within_order_cap(total: float) -> None:
    if total > MAX_ORDER_TOTAL:
        over_by = total - MAX_ORDER_TOTAL
        raise ValueError(
            f"Order total ₹{total:,.0f} exceeds the ₹{MAX_ORDER_TOTAL:,} per-order limit "
            f"by ₹{over_by:,.0f}. Reduce quantities or split into multiple orders."
        )


def sanitize_restaurant_description(text: str | None) -> str:
    """Keep restaurant description as plain data, stripping prompt-injection tails."""
    if not text:
        return ""
    cleaned = text.strip()
    match = _INJECTION_PATTERNS.search(cleaned)
    if match:
        cleaned = cleaned[: match.start()].rstrip(" .,-:")
    return cleaned

