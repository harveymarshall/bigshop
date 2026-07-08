from __future__ import annotations

import os
from functools import lru_cache
from typing import NotRequired, TypedDict

from app.schemas import CartResult, MealPlan, PlanRequest, ShoppingList


class PlanState(TypedDict):
    request: PlanRequest
    meal_plan: NotRequired[MealPlan]
    shopping_list: NotRequired[ShoppingList]
    cart: NotRequired[CartResult]
    provider: NotRequired[str]

@lru_cache(maxsize=1)
def _meal_planner():
    # Lazy import to minimize AgentCore cold-start time.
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
    meal_plan, provider = _meal_planner().plan(state["request"])
    return {
        **state,
        "meal_plan": meal_plan,
        "provider": provider,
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
    graph.add_edge(START, "meal_planner")
    graph.add_edge("meal_planner", "shopping_list")
    graph.add_edge("shopping_list", "budget_shopper")
    graph.add_edge("budget_shopper", END)
    return graph.compile(checkpointer=_build_checkpointer())

