export const CITIES = [
  "Bengaluru",
  "Chennai",
  "Delhi",
  "Hyderabad",
  "Mumbai",
  "Pune",
] as const;

export const CUISINES = [
  "Biryani",
  "Chinese",
  "Desserts",
  "Healthy",
  "North Indian",
  "Seafood",
  "South Indian",
  "Street Food",
] as const;

export const COMMON_ALLERGENS = [
  "dairy",
  "gluten",
  "nuts",
  "peanuts",
  "sesame",
  "shellfish",
  "soy",
] as const;

export function cuisineImage(cuisine: string): string {
  const key = cuisine.trim().toLowerCase();
  const map: Record<string, string> = {
    biryani: "/images/biryani.jpg",
    "south indian": "/images/south-indian.jpg",
    "north indian": "/images/north-indian.jpg",
    "street food": "/images/street-food.jpg",
    chinese: "/images/chinese.jpg",
    healthy: "/images/healthy.jpg",
    desserts: "/images/desserts.jpg",
    seafood: "/images/seafood.jpg",
  };
  return map[key] || "/images/north-indian.jpg";
}

export function formatRupees(amount: number): string {
  const rounded = Number.isInteger(amount) ? amount : Number(amount.toFixed(2));
  return `₹${rounded.toLocaleString("en-IN")}`;
}

export function formatPriceBand(band: number): string {
  const clamped = Math.max(1, Math.min(4, Math.round(band)));
  return "₹".repeat(clamped);
}

export function formatSpice(level: number): string {
  if (level <= 0) return "No spice";
  if (level === 1) return "Mild";
  if (level === 2) return "Light";
  if (level === 3) return "Medium";
  if (level === 4) return "Hot";
  return "Very hot";
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDietLabel(diet: string): string {
  const map: Record<string, string> = {
    veg: "Veg",
    jain: "Jain",
    eggetarian: "Egg",
    egg: "Egg",
    nonveg: "Non-veg",
  };
  return map[diet.toLowerCase()] || diet;
}
