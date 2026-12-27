export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";

export interface Profile {
  address: string | null;
  city: string;
  diet: DietType;
  allergens: string[];
  budget: number;
}

export interface SignupPayload extends Profile {
  email: string;
  password: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface AuthTokenResponse {
  token: string;
}

export interface RestaurantOut {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km: number | null;
  eta_minutes: number;
}

export interface RestaurantSearchResponse {
  total: number;
  limit: number;
  offset: number;
  restaurants: RestaurantOut[];
}

export interface RestaurantSearchParams {
  city?: string;
  cuisine?: string;
  query?: string;
  min_rating?: number;
  max_price_band?: number;
  open_only?: boolean;
  sort_by?: "rating" | "eta" | "price_band";
  limit?: number;
  offset?: number;
}

export interface DishOut {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg" | string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  eta_minutes: number;
  diet_ok: boolean;
  allergen_conflicts: string[];
  safe: boolean;
}

export interface MenuResponse {
  restaurant: RestaurantOut;
  distance_km: number | null;
  count: number;
  dishes: DishOut[];
}

export interface DishSearchOut extends DishOut {
  restaurant_name: string;
  restaurant_cuisine: string;
  restaurant_city: string;
  restaurant_rating: number;
  restaurant_is_open: boolean;
  distance_km: number | null;
}

export interface DishSearchResponse {
  total: number;
  limit: number;
  offset: number;
  dishes: DishSearchOut[];
}

export interface DishSearchParams {
  city?: string;
  cuisine?: string;
  query?: string;
  diet?: string;
  jain_only?: boolean;
  max_spice?: number;
  max_price?: number;
  exclude_allergens?: string[];
  open_only?: boolean;
  safe_only?: boolean;
  sort_by?: "rating" | "eta" | "price";
  limit?: number;
  offset?: number;
}

export interface UnifiedSearchResponse {
  query: string;
  restaurants: RestaurantSearchResponse;
  dishes: DishSearchResponse;
}

export interface UnifiedSearchParams {
  query?: string;
  city?: string;
  cuisine?: string;
  diet?: string;
  jain_only?: boolean;
  max_spice?: number;
  max_price?: number;
  min_rating?: number;
  max_price_band?: number;
  exclude_allergens?: string[];
  open_only?: boolean;
  safe_only?: boolean;
  restaurant_sort?: "rating" | "eta" | "price_band";
  dish_sort?: "rating" | "eta" | "price";
  restaurant_limit?: number;
  restaurant_offset?: number;
  dish_limit?: number;
  dish_offset?: number;
}

export interface MenuQueryParams {
  diet?: string;
  jain_only?: boolean;
  max_spice?: number;
  max_price?: number;
  exclude_allergens?: string[];
  query?: string;
  safe_only?: boolean;
}

export interface CartRestaurantOut {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  is_open: boolean;
}

export interface CartItemOut {
  dish_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  allergens: string[];
  price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
}

export interface CartResponse {
  cart_id: string;
  restaurant: CartRestaurantOut | null;
  items: CartItemOut[];
  item_count: number;
  subtotal: number;
  max_order_total: number;
  eta_minutes: number | null;
  cart_hash: string;
}

export interface OrderItemOut {
  dish_id: string;
  name: string;
  price: number;
  quantity: number;
  line_total: number;
}

export interface OrderPreviewResponse {
  confirmation_id: string;
  restaurant: CartRestaurantOut;
  items: CartItemOut[];
  item_count: number;
  subtotal: number;
  total: number;
  eta_minutes: number;
  cart_hash: string;
  expires_at: string;
}

export interface OrderResponse {
  id: string;
  restaurant_id: string;
  confirmation_id: string;
  status: string;
  total: number;
  eta_minutes: number;
  created_at: string;
  items: OrderItemOut[];
}

export interface OrderListResponse {
  count: number;
  orders: OrderResponse[];
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ChatThreadSummary {
  id: string;
  title: string;
  last_message_preview: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface ChatThreadListResponse {
  threads: ChatThreadSummary[];
}

export interface ChatHistoryMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tool_calls: ToolCallTrace[];
  recommended_dish_ids: string[];
  recommended_dishes: RecommendedDish[];
  created_at: string;
}

export interface ChatThreadDetailResponse {
  thread: ChatThreadSummary;
  messages: ChatHistoryMessage[];
}

export interface ToolCallTrace {
  name: string;
  args: Record<string, unknown>;
  result_preview: string;
  blocked: boolean;
}

export interface PendingAction {
  tool_name: string;
  args: Record<string, unknown>;
  description: string;
}

export interface RecommendedDish {
  id: string;
  name: string;
  price: number;
  restaurant_id: string;
  restaurant_name: string;
  veg_type: string;
  safe: boolean;
}

export interface GenieResponse {
  reply: string;
  needs_confirmation: boolean;
  pending_confirmation_id: string | null;
  recommended_dish_ids: string[];
  recommended_dishes?: RecommendedDish[];
  thread_id: string;
  pending_action: PendingAction | null;
  tool_calls: ToolCallTrace[];
}

export interface ChatRequest {
  message: string;
  history?: ChatMessage[];
  thread_id?: string | null;
  pending_confirmation_id?: string | null;
}

export interface ResumeRequest {
  thread_id: string;
  decision: "approve" | "reject";
  message?: string | null;
}

export interface UserPreference {
  key: string;
  text: string;
  polarity: "like" | "dislike" | "neutral";
  source: string;
  status: "active" | "candidate";
  hits: number;
  updated_at: string;
}

export interface OrderTasteSummary {
  order_count: number;
  top_cuisines: string[];
  top_dishes: string[];
  avg_spice_level: number | null;
}

export interface MemoriesResponse {
  preferences: UserPreference[];
  order_history_summary: OrderTasteSummary;
}
