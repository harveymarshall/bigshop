from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from app.agents.budget_shopper import BudgetShopperAgent
from app.agents.shopping_list import ShoppingListAgent
from app.schemas import CartResult, MealPlan, PlanRequest, Shop, ShoppingList
from app.tools.grocery_cli import get_basket
from app.tools.grocery_search import search_products


@dataclass
class ToolContext:
    request: PlanRequest
    meal_plan: MealPlan | None = None
    shopping_list: ShoppingList | None = None
    cart: CartResult | None = None


@dataclass
class ToolExecutionState:
    context: ToolContext
    tool_calls: list[str] = field(default_factory=list)


def bedrock_tool_config() -> dict[str, Any]:
    return {
        "tools": [
            {
                "toolSpec": {
                    "name": "build_shopping_list",
                    "description": (
                        "Aggregate ingredients from a meal plan into a deduplicated shopping list. "
                        "Call this after designing a meal plan and before pricing the cart."
                    ),
                    "inputSchema": {
                        "json": {
                            "type": "object",
                            "properties": {
                                "meal_plan": {
                                    "type": "object",
                                    "description": "Meal plan with meals array.",
                                    "properties": {
                                        "meals": {
                                            "type": "array",
                                            "items": {"type": "object"},
                                        }
                                    },
                                    "required": ["meals"],
                                }
                            },
                            "required": ["meal_plan"],
                        }
                    },
                }
            },
            {
                "toolSpec": {
                    "name": "search_grocery_products",
                    "description": (
                        "Search Tesco or Sainsbury's for grocery products using the uk-grocery-cli. "
                        "Returns live product candidates with prices."
                    ),
                    "inputSchema": {
                        "json": {
                            "type": "object",
                            "properties": {
                                "shop": {
                                    "type": "string",
                                    "enum": ["tesco", "sainsburys"],
                                    "description": "Supermarket to search.",
                                },
                                "query": {
                                    "type": "string",
                                    "description": "Ingredient or product search query.",
                                },
                            },
                            "required": ["shop", "query"],
                        }
                    },
                }
            },
            {
                "toolSpec": {
                    "name": "build_cart",
                    "description": (
                        "Price a shopping list by searching the selected supermarket for each ingredient "
                        "and selecting the cheapest match. Returns cart total and budget status."
                    ),
                    "inputSchema": {
                        "json": {
                            "type": "object",
                            "properties": {
                                "shop": {
                                    "type": "string",
                                    "enum": ["tesco", "sainsburys"],
                                },
                                "budget_gbp": {
                                    "type": "number",
                                    "description": "Weekly grocery budget in GBP.",
                                },
                                "shopping_list": {
                                    "type": "object",
                                    "description": "Shopping list with items array.",
                                    "properties": {
                                        "items": {
                                            "type": "array",
                                            "items": {"type": "object"},
                                        }
                                    },
                                    "required": ["items"],
                                },
                            },
                            "required": ["shop", "budget_gbp", "shopping_list"],
                        }
                    },
                }
            },
            {
                "toolSpec": {
                    "name": "get_grocery_basket",
                    "description": (
                        "Fetch the current grocery basket from uk-grocery-cli for diagnostics "
                        "or to verify provider authentication."
                    ),
                    "inputSchema": {
                        "json": {
                            "type": "object",
                            "properties": {
                                "shop": {
                                    "type": "string",
                                    "enum": ["tesco", "sainsburys"],
                                }
                            },
                            "required": ["shop"],
                        }
                    },
                }
            },
        ]
    }


def _build_shopping_list(meal_plan_payload: dict[str, Any], state: ToolExecutionState) -> dict[str, Any]:
    meal_plan = MealPlan.model_validate(meal_plan_payload)
    shopping_list = ShoppingListAgent().build(meal_plan)
    state.context.meal_plan = meal_plan
    state.context.shopping_list = shopping_list
    return shopping_list.model_dump()


def _search_grocery_products(shop: Shop, query: str) -> dict[str, Any]:
    candidates, source_path = search_products(shop, query)
    return {
        "query": query,
        "shop": shop,
        "source_path": source_path,
        "products": [candidate.model_dump() for candidate in candidates],
        "count": len(candidates),
    }


def _build_cart(
    shop: Shop,
    budget_gbp: float,
    shopping_list_payload: dict[str, Any],
    state: ToolExecutionState,
) -> dict[str, Any]:
    shopping_list = ShoppingList.model_validate(shopping_list_payload)
    state.context.shopping_list = shopping_list
    request = state.context.request.model_copy(update={"shop": shop, "budget_gbp": budget_gbp})
    cart = BudgetShopperAgent().build_cart(request, shopping_list)
    state.context.cart = cart
    return cart.model_dump()


def _get_grocery_basket(shop: Shop) -> dict[str, Any]:
    basket = get_basket(shop)
    return {"shop": shop, "basket": basket}


def execute_tool(name: str, tool_input: dict[str, Any], state: ToolExecutionState) -> dict[str, Any]:
    state.tool_calls.append(name)
    if name == "build_shopping_list":
        meal_plan_payload = tool_input.get("meal_plan")
        if not isinstance(meal_plan_payload, dict):
            raise ValueError("build_shopping_list requires a meal_plan object")
        return _build_shopping_list(meal_plan_payload, state)

    if name == "search_grocery_products":
        shop = tool_input.get("shop")
        query = tool_input.get("query")
        if not isinstance(shop, str) or not isinstance(query, str):
            raise ValueError("search_grocery_products requires shop and query")
        return _search_grocery_products(shop, query)  # type: ignore[arg-type]

    if name == "build_cart":
        shop = tool_input.get("shop")
        budget_gbp = tool_input.get("budget_gbp")
        shopping_list_payload = tool_input.get("shopping_list")
        if not isinstance(shop, str) or not isinstance(shopping_list_payload, dict):
            raise ValueError("build_cart requires shop and shopping_list")
        if not isinstance(budget_gbp, (int, float)):
            raise ValueError("build_cart requires budget_gbp")
        return _build_cart(shop, float(budget_gbp), shopping_list_payload, state)  # type: ignore[arg-type]

    if name == "get_grocery_basket":
        shop = tool_input.get("shop")
        if not isinstance(shop, str):
            raise ValueError("get_grocery_basket requires shop")
        return _get_grocery_basket(shop)  # type: ignore[arg-type]

    raise ValueError(f"Unknown tool: {name}")


def tool_result_content(result: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"json": result}]


def tool_result_text(result: dict[str, Any]) -> str:
    return json.dumps(result, default=str)
