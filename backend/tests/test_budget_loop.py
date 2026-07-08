from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app.agents import supervisor
from app.agents.budget_optimizer import is_better_attempt, over_budget_amount
from app.schemas import (
    CartLineItem,
    CartResult,
    IngredientQuantity,
    MealPlan,
    MealPlanItem,
    PlanRequest,
    ShoppingList,
    ShoppingListItem,
)


def setup_function() -> None:
    main.os.environ["USE_DEPLOYED_AGENTCORE"] = "false"


def _cart(total: float, budget: float) -> CartResult:
    return CartResult(
        line_items=[
            CartLineItem(
                ingredient="test",
                product_id="p1",
                name="test",
                price_gbp=total,
                qty=1,
                total_gbp=total,
                source="mock",
                substitution_note=None,
            )
        ],
        total_gbp=total,
        budget_gbp=budget,
        within_budget=total <= budget,
        notes=[],
    )


def test_over_budget_amount_clamps() -> None:
    assert over_budget_amount(50, 49.99) == 0.0
    assert over_budget_amount(50, 50) == 0.0
    assert over_budget_amount(50, 50.01) == 0.01


def test_is_better_attempt_prefers_within_budget() -> None:
    budget = 50.0
    over = _cart(55, budget)
    within = _cart(49, budget)
    assert is_better_attempt(within, over, budget) is True
    assert is_better_attempt(over, within, budget) is False


def test_is_better_attempt_prefers_closest_within_budget() -> None:
    budget = 50.0
    within_cheap = _cart(40, budget)
    within_close = _cart(49, budget)
    assert is_better_attempt(within_close, within_cheap, budget) is True


def test_is_better_attempt_prefers_lower_when_both_over() -> None:
    budget = 50.0
    over_more = _cart(70, budget)
    over_less = _cart(60, budget)
    assert is_better_attempt(over_less, over_more, budget) is True


class _FakeMealPlanner:
    def __init__(self) -> None:
        self.calls: int = 0

    def plan(self, request: PlanRequest, revision=None):  # type: ignore[no-untyped-def]
        self.calls += 1
        ingredient = "expensive" if self.calls == 1 else "cheap"
        meal_plan = MealPlan(
            meals=[
                MealPlanItem(
                    day=1,
                    meal_type="dinner",
                    name=f"meal-{ingredient}",
                    servings=request.num_people,
                    estimated_cost_gbp=0,
                    ingredients=[
                        IngredientQuantity(ingredient=ingredient, quantity=1, unit="whole", category="pantry")
                    ],
                )
            ]
        )
        return meal_plan, "demo"


class _FakeShoppingList:
    def build(self, meal_plan: MealPlan) -> ShoppingList:
        ingredient = meal_plan.meals[0].ingredients[0]
        return ShoppingList(
            items=[
                ShoppingListItem(
                    ingredient=ingredient.ingredient,
                    quantity=ingredient.quantity,
                    unit=ingredient.unit,
                    category=ingredient.category,
                )
            ]
        )


class _FakeBudgetShopper:
    def build_cart(self, request: PlanRequest, shopping_list: ShoppingList) -> CartResult:
        ingredient = shopping_list.items[0].ingredient
        if ingredient == "expensive":
            total = request.budget_gbp + 10
        else:
            total = request.budget_gbp - 1
        return _cart(total, request.budget_gbp)


def test_api_retries_until_within_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    planner = _FakeMealPlanner()
    monkeypatch.setattr(supervisor, "_meal_planner", lambda: planner)
    monkeypatch.setattr(supervisor, "_shopping_list_builder", lambda: _FakeShoppingList())
    monkeypatch.setattr(supervisor, "_budget_shopper", lambda: _FakeBudgetShopper())

    # Swap the global graph used by the API for this test.
    monkeypatch.setattr(main, "graph", supervisor.compile_graph())

    client = TestClient(main.app)
    response = client.post(
        "/api/plan",
        json={
            "budget_gbp": 50,
            "num_people": 2,
            "shop": "tesco",
            "dietary_preferences": [],
            "days": 1,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["cart"]["within_budget"] is True
    assert payload["budget_fit"]["status"] == "within_budget"
    assert payload["budget_fit"]["attempts"] == 2
    assert planner.calls == 2


def test_api_returns_closest_match_with_approval(monkeypatch: pytest.MonkeyPatch) -> None:
    class AlwaysOverPlanner(_FakeMealPlanner):
        def plan(self, request: PlanRequest, revision=None):  # type: ignore[no-untyped-def]
            self.calls += 1
            ingredient = "expensive" if self.calls == 1 else "less-expensive"
            meal_plan = MealPlan(
                meals=[
                    MealPlanItem(
                        day=1,
                        meal_type="dinner",
                        name=f"meal-{ingredient}",
                        servings=request.num_people,
                        estimated_cost_gbp=0,
                        ingredients=[
                            IngredientQuantity(ingredient=ingredient, quantity=1, unit="whole", category="pantry")
                        ],
                    )
                ]
            )
            return meal_plan, "demo"

    class AlwaysOverBudgetShopper(_FakeBudgetShopper):
        def build_cart(self, request: PlanRequest, shopping_list: ShoppingList) -> CartResult:
            ingredient = shopping_list.items[0].ingredient
            if ingredient == "expensive":
                total = request.budget_gbp + 15
            else:
                total = request.budget_gbp + 5
            return _cart(total, request.budget_gbp)

    planner = AlwaysOverPlanner()
    monkeypatch.setenv("BUDGET_OPTIMIZATION_MAX_ATTEMPTS", "2")
    monkeypatch.setattr(supervisor, "_meal_planner", lambda: planner)
    monkeypatch.setattr(supervisor, "_shopping_list_builder", lambda: _FakeShoppingList())
    monkeypatch.setattr(supervisor, "_budget_shopper", lambda: AlwaysOverBudgetShopper())
    monkeypatch.setattr(main, "graph", supervisor.compile_graph())

    client = TestClient(main.app)
    response = client.post(
        "/api/plan",
        json={
            "budget_gbp": 50,
            "num_people": 2,
            "shop": "tesco",
            "dietary_preferences": [],
            "days": 1,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["cart"]["within_budget"] is False
    assert payload["budget_fit"]["status"] == "closest_match"
    assert payload["budget_fit"]["requires_user_approval"] is True
    assert payload["budget_fit"]["attempts"] == 2
    assert payload["cart"]["total_gbp"] == 55
    assert planner.calls == 2


