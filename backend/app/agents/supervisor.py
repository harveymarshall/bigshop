from __future__ import annotations

from typing import NotRequired, TypedDict

from app.agents.runner import run_plan_agent
from app.schemas import BudgetFit, CartResult, MealPlan, PlanRequest, ShoppingList


class PlanState(TypedDict):
    request: PlanRequest
    meal_plan: NotRequired[MealPlan]
    shopping_list: NotRequired[ShoppingList]
    cart: NotRequired[CartResult]
    provider: NotRequired[str]
    attempt: NotRequired[int]
    budget_fit: NotRequired[BudgetFit]


def compile_graph():
    """Backward-compatible shim that forwards to the tool-based meal shop agent."""

    class _AgentGraph:
        def invoke(self, state: PlanState, config: dict | None = None) -> PlanState:
            _ = config
            result = run_plan_agent(state["request"])
            return {
                "request": state["request"],
                "meal_plan": result.meal_plan,
                "shopping_list": result.shopping_list,
                "cart": result.cart,
                "provider": result.provider,
                "budget_fit": result.budget_fit,
            }

    return _AgentGraph()
