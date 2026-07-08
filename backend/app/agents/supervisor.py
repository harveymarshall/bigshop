from __future__ import annotations

import os
from functools import lru_cache
from typing import NotRequired, TypedDict

from app.agents.budget_optimizer import (
    budget_fit_from_cart,
    build_revision_context,
    is_better_attempt,
    max_budget_optimization_attempts,
)
from app.schemas import BudgetFit, BudgetRevisionContext, CartResult, MealPlan, PlanRequest, ShoppingList


class PlanState(TypedDict):
    request: PlanRequest
    meal_plan: NotRequired[MealPlan]
    shopping_list: NotRequired[ShoppingList]
    cart: NotRequired[CartResult]
    provider: NotRequired[str]
    attempt: NotRequired[int]
    revision: NotRequired[BudgetRevisionContext]
    best_meal_plan: NotRequired[MealPlan]
    best_shopping_list: NotRequired[ShoppingList]
    best_cart: NotRequired[CartResult]
    budget_fit: NotRequired[BudgetFit]

@lru_cache(maxsize=1)
def _meal_planner():
    from app.agentcore_runtime import use_deployed_agentcore

    # Lazy import to minimize AgentCore cold-start time.
    if use_deployed_agentcore():
        from app.agents.meal_planner_agentcore import AgentCoreMealPlannerAgent

        return AgentCoreMealPlannerAgent()

    from app.agents.meal_planner import MealPlannerAgent

    return MealPlannerAgent()


@lru_cache(maxsize=1)
def _shopping_list_builder():
    from app.agents.shopping_list import ShoppingListAgent

    return ShoppingListAgent()


@lru_cache(maxsize=1)
def _budget_shopper():
    from app.agents.budget_shopper import BudgetShopperAgent

    return BudgetShopperAgent()


def _meal_planner_node(state: PlanState) -> PlanState:
    attempt = int(state.get("attempt") or 1)
    revision = state.get("revision")
    meal_plan, provider = _meal_planner().plan(state["request"], revision=revision)
    return {
        **state,
        "meal_plan": meal_plan,
        "provider": provider,
        "attempt": attempt,
    }


def _shopping_list_node(state: PlanState) -> PlanState:
    shopping_list = _shopping_list_builder().build(state["meal_plan"])
    return {
        **state,
        "shopping_list": shopping_list,
    }


def _budget_shopper_node(state: PlanState) -> PlanState:
    cart = _budget_shopper().build_cart(state["request"], state["shopping_list"])
    return {
        **state,
        "cart": cart,
    }


def _evaluate_budget_node(state: PlanState) -> PlanState:
    request = state["request"]
    attempt = int(state.get("attempt") or 1)
    max_attempts = max_budget_optimization_attempts()

    meal_plan = state["meal_plan"]
    shopping_list = state["shopping_list"]
    cart = state["cart"]

    best_cart = state.get("best_cart")
    if is_better_attempt(cart, best_cart, request.budget_gbp):
        state = {
            **state,
            "best_meal_plan": meal_plan,
            "best_shopping_list": shopping_list,
            "best_cart": cart,
        }
        best_cart = cart

    if cart.within_budget:
        return {
            **state,
            "revision": None,
            "budget_fit": budget_fit_from_cart(cart, attempts=attempt, requires_approval=False),
        }

    if attempt < max_attempts:
        next_attempt = attempt + 1
        revision = build_revision_context(
            request=request,
            cart=cart,
            meal_plan=meal_plan,
            attempt=next_attempt,
        )
        return {
            **state,
            "attempt": next_attempt,
            "revision": revision,
        }

    best_meal_plan = state.get("best_meal_plan", meal_plan)
    best_shopping_list = state.get("best_shopping_list", shopping_list)
    best_cart_final = state.get("best_cart", cart)
    return {
        **state,
        "meal_plan": best_meal_plan,
        "shopping_list": best_shopping_list,
        "cart": best_cart_final,
        "revision": None,
        "budget_fit": budget_fit_from_cart(best_cart_final, attempts=attempt, requires_approval=True),
    }


def _budget_route(state: PlanState) -> str:
    budget_fit = state.get("budget_fit")
    if budget_fit is not None:
        return "done"
    return "retry"


def _build_checkpointer():
    # Lazy imports to reduce cold-start cost in AgentCore.
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph_checkpoint_aws import AgentCoreMemorySaver

    memory_id = os.getenv("AGENTCORE_MEMORY_ID")
    if memory_id:
        return AgentCoreMemorySaver(
            memory_id=memory_id,
            region_name=os.getenv("AWS_REGION", "us-east-1"),
        )
    return InMemorySaver()


def compile_graph():
    # Lazy imports to reduce cold-start cost in AgentCore.
    from langgraph.graph import END, START, StateGraph

    graph = StateGraph(PlanState)
    graph.add_node("meal_planner", _meal_planner_node)
    graph.add_node("shopping_list", _shopping_list_node)
    graph.add_node("budget_shopper", _budget_shopper_node)
    graph.add_node("evaluate_budget", _evaluate_budget_node)
    graph.add_edge(START, "meal_planner")
    graph.add_edge("meal_planner", "shopping_list")
    graph.add_edge("shopping_list", "budget_shopper")
    graph.add_edge("budget_shopper", "evaluate_budget")
    graph.add_conditional_edges(
        "evaluate_budget",
        _budget_route,
        {"done": END, "retry": "meal_planner"},
    )
    return graph.compile(checkpointer=_build_checkpointer())

