from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app.agents import meal_shop_agent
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
from app.tools.registry import ToolContext, ToolExecutionState, execute_tool


def setup_function() -> None:
    import os

    os.environ["USE_DEPLOYED_AGENTCORE"] = "false"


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


class _FakeAttemptRunner:
    def __init__(self) -> None:
        self.calls = 0

    def attempt(self, request: PlanRequest, revision=None):  # type: ignore[no-untyped-def]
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
        shopping_list = ShoppingList(
            items=[
                ShoppingListItem(
                    ingredient=ingredient,
                    quantity=1,
                    unit="whole",
                    category="pantry",
                )
            ]
        )
        if ingredient == "expensive":
            cart = _cart(request.budget_gbp + 10, request.budget_gbp)
        else:
            cart = _cart(request.budget_gbp - 1, request.budget_gbp)

        state = ToolExecutionState(
            context=ToolContext(
                request=request,
                meal_plan=meal_plan,
                shopping_list=shopping_list,
                cart=cart,
            )
        )
        return meal_plan, "demo", state


def test_api_retries_until_within_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_runner = _FakeAttemptRunner()
    monkeypatch.setattr(meal_shop_agent.MealShopAgent, "_attempt", fake_runner.attempt)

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
    assert fake_runner.calls == 2


def test_api_returns_closest_match_with_approval(monkeypatch: pytest.MonkeyPatch) -> None:
    class AlwaysOverRunner(_FakeAttemptRunner):
        def attempt(self, request: PlanRequest, revision=None):  # type: ignore[no-untyped-def]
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
            shopping_list = ShoppingList(
                items=[
                    ShoppingListItem(
                        ingredient=ingredient,
                        quantity=1,
                        unit="whole",
                        category="pantry",
                    )
                ]
            )
            total = request.budget_gbp + (15 if ingredient == "expensive" else 5)
            cart = _cart(total, request.budget_gbp)
            state = ToolExecutionState(
                context=ToolContext(
                    request=request,
                    meal_plan=meal_plan,
                    shopping_list=shopping_list,
                    cart=cart,
                )
            )
            return meal_plan, "demo", state

    fake_runner = AlwaysOverRunner()
    monkeypatch.setenv("BUDGET_OPTIMIZATION_MAX_ATTEMPTS", "2")
    monkeypatch.setattr(meal_shop_agent.MealShopAgent, "_attempt", fake_runner.attempt)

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
    assert fake_runner.calls == 2


def test_execute_tool_builds_shopping_list_and_cart() -> None:
    request = PlanRequest(
        budget_gbp=50,
        num_people=2,
        shop="tesco",
        days=1,
    )
    meal_plan = MealPlan(
        meals=[
            MealPlanItem(
                day=1,
                meal_type="dinner",
                name="Pasta",
                servings=2,
                estimated_cost_gbp=5,
                ingredients=[
                    IngredientQuantity(ingredient="pasta", quantity=500, unit="g", category="pantry")
                ],
            )
        ]
    )
    state = ToolExecutionState(context=ToolContext(request=request))
    execute_tool("build_shopping_list", {"meal_plan": meal_plan.model_dump()}, state)
    execute_tool(
        "build_cart",
        {
            "shop": "tesco",
            "budget_gbp": 50,
            "shopping_list": state.context.shopping_list.model_dump(),
        },
        state,
    )
    assert state.context.shopping_list is not None
    assert state.context.cart is not None
    assert len(state.context.shopping_list.items) == 1
