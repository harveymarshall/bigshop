export type Shop = 'tesco' | 'sainsburys'
export type MealType = 'breakfast' | 'lunch' | 'dinner'

export interface PlanRequest {
  budget_gbp: number
  num_people: number
  shop: Shop
  dietary_preferences: string[]
  days: number
  meal_types: MealType[]
  repeat_breakfasts: boolean
  breakfast_repeat_count: number
  repeat_lunches: boolean
  lunch_repeat_count: number
}

export interface IngredientQuantity {
  ingredient: string
  quantity: number
  unit: string
  category: string
}

export interface MealPlanItem {
  day: number
  meal_type: MealType
  name: string
  servings: number
  estimated_cost_gbp: number
  ingredients: IngredientQuantity[]
}

export interface MealPlan {
  meals: MealPlanItem[]
}

export interface ShoppingListItem {
  ingredient: string
  quantity: number
  unit: string
  category: string
}

export interface ShoppingList {
  items: ShoppingListItem[]
}

export interface CartLineItem {
  ingredient: string
  product_id: string
  name: string
  price_gbp: number
  qty: number
  total_gbp: number
  source: 'cli' | 'browser' | 'mock' | 'estimate'
  substitution_note: string | null
}

export interface CartResult {
  line_items: CartLineItem[]
  total_gbp: number
  budget_gbp: number
  within_budget: boolean
  notes: string[]
}

export type BudgetFitStatus = 'within_budget' | 'closest_match'

export interface BudgetFit {
  status: BudgetFitStatus
  attempts: number
  over_budget_gbp: number
  requires_user_approval: boolean
}

export interface PlanResult {
  meal_plan: MealPlan
  shopping_list: ShoppingList
  cart: CartResult
  provider: 'bedrock' | 'demo'
  budget_fit: BudgetFit | null
}

export interface GroceryCliToolStatus {
  available: boolean
  authenticated: boolean
  status: string
  detail: string
}

export interface ToolingHealth {
  grocery_cli: Record<Shop, GroceryCliToolStatus>
  browser_enabled: boolean
  require_live_grocery: boolean
  planner_mode: 'local' | 'agentcore'
  agentcore_runtime_configured: boolean
}

