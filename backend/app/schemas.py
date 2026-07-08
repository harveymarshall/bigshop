from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


Shop = Literal["tesco", "sainsburys"]
MealType = Literal["breakfast", "lunch", "dinner"]
BudgetFitStatus = Literal["within_budget", "closest_match"]


class IngredientQuantity(BaseModel):
    ingredient: str
    quantity: float = Field(..., gt=0)
    unit: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)


class PlanRequest(BaseModel):
    budget_gbp: float = Field(..., gt=0, description="Total weekly grocery budget in GBP.")
    num_people: int = Field(..., ge=1, le=12)
    shop: Shop
    dietary_preferences: list[str] = Field(default_factory=list)
    days: int = Field(default=7, ge=1, le=14)
    meal_types: list[MealType] = Field(default_factory=lambda: ["dinner"])
    repeat_breakfasts: bool = False
    breakfast_repeat_count: int = Field(default=1, ge=1, le=14)
    repeat_lunches: bool = False
    lunch_repeat_count: int = Field(default=1, ge=1, le=14)
    # Used when routing to AgentCore for meal-planner revisions.
    # When enabled, the AgentCore runtime should generate just one meal plan
    # (no internal cart pricing / loop) using this revision context (if any).
    planner_only: bool = False
    budget_revision_context: BudgetRevisionContext | None = None

    @field_validator("dietary_preferences", mode="before")
    @classmethod
    def normalize_preferences(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        raise TypeError("dietary_preferences must be a string or a list of strings")

    @field_validator("meal_types", mode="before")
    @classmethod
    def normalize_meal_types(cls, value: object) -> list[str]:
        if value is None:
            return ["dinner"]
        if isinstance(value, str):
            normalized = [item.strip().lower() for item in value.split(",") if item.strip()]
        elif isinstance(value, list):
            normalized = [str(item).strip().lower() for item in value if str(item).strip()]
        else:
            raise TypeError("meal_types must be a string or a list of strings")

        deduped: list[str] = []
        for meal_type in normalized:
            if meal_type not in deduped:
                deduped.append(meal_type)
        return deduped or ["dinner"]

    @model_validator(mode="after")
    def normalize_repeat_controls(self) -> "PlanRequest":
        if "breakfast" not in self.meal_types:
            self.repeat_breakfasts = False
        if "lunch" not in self.meal_types:
            self.repeat_lunches = False
        if not self.repeat_breakfasts:
            self.breakfast_repeat_count = 1
        if not self.repeat_lunches:
            self.lunch_repeat_count = 1
        self.breakfast_repeat_count = min(self.breakfast_repeat_count, self.days)
        self.lunch_repeat_count = min(self.lunch_repeat_count, self.days)
        return self


class MealPlanItem(BaseModel):
    day: int = Field(..., ge=1)
    meal_type: MealType = "dinner"
    name: str = Field(..., min_length=1)
    servings: int = Field(..., ge=1)
    estimated_cost_gbp: float = Field(..., ge=0)
    ingredients: list[IngredientQuantity] = Field(default_factory=list)


class MealPlan(BaseModel):
    meals: list[MealPlanItem] = Field(default_factory=list)


class ShoppingListItem(BaseModel):
    ingredient: str = Field(..., min_length=1)
    quantity: float = Field(..., gt=0)
    unit: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)


class ShoppingList(BaseModel):
    items: list[ShoppingListItem] = Field(default_factory=list)


class ProductCandidate(BaseModel):
    product_id: str
    name: str
    price_gbp: float = Field(..., ge=0)
    unit_price: str | None = None
    size: str | None = None
    source: Literal["cli", "browser"]


class CartLineItem(BaseModel):
    ingredient: str
    product_id: str
    name: str
    price_gbp: float = Field(..., ge=0)
    qty: int = Field(default=1, ge=1)
    total_gbp: float = Field(..., ge=0)
    source: Literal["cli", "browser", "mock", "estimate"]
    substitution_note: str | None = None


class CartResult(BaseModel):
    line_items: list[CartLineItem] = Field(default_factory=list)
    total_gbp: float = Field(..., ge=0)
    budget_gbp: float = Field(..., ge=0)
    within_budget: bool
    notes: list[str] = Field(default_factory=list)


class BudgetLineItemSummary(BaseModel):
    ingredient: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    total_gbp: float = Field(..., ge=0)


class BudgetRevisionContext(BaseModel):
    attempt: int = Field(..., ge=1)
    budget_gbp: float = Field(..., gt=0)
    cart_total_gbp: float = Field(..., ge=0)
    over_budget_gbp: float = Field(..., ge=0)
    top_line_items: list[BudgetLineItemSummary] = Field(default_factory=list)
    prior_plan_summary: str | None = None


class BudgetFit(BaseModel):
    status: BudgetFitStatus
    attempts: int = Field(..., ge=1)
    over_budget_gbp: float = Field(..., ge=0)
    requires_user_approval: bool = False


class PlanResult(BaseModel):
    meal_plan: MealPlan
    shopping_list: ShoppingList
    cart: CartResult
    provider: Literal["bedrock", "demo"]
    budget_fit: BudgetFit | None = None

