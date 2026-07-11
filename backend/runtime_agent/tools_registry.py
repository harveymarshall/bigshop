from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from schemas import (
    CartLineItem,
    CartResult,
    MealPlan,
    PlanRequest,
    ShoppingList,
    ShoppingListItem,
)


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
                    "description": "Aggregate ingredients from a meal plan into a deduplicated shopping list.",
                    "inputSchema": {
                        "json": {
                            "type": "object",
                            "properties": {
                                "meal_plan": {
                                    "type": "object",
                                    "properties": {"meals": {"type": "array", "items": {"type": "object"}}},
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
                    "description": "Search for grocery products. Returns estimated prices in the AgentCore runtime.",
                    "inputSchema": {
                        "json": {
                            "type": "object",
                            "properties": {
                                "shop": {"type": "string", "enum": ["tesco", "sainsburys"]},
                                "query": {"type": "string"},
                            },
                            "required": ["shop", "query"],
                        }
                    },
                }
            },
            {
                "toolSpec": {
                    "name": "build_cart",
                    "description": "Price a shopping list and return cart total and budget status.",
                    "inputSchema": {
                        "json": {
                            "type": "object",
                            "properties": {
                                "shop": {"type": "string", "enum": ["tesco", "sainsburys"]},
                                "budget_gbp": {"type": "number"},
                                "shopping_list": {
                                    "type": "object",
                                    "properties": {"items": {"type": "array", "items": {"type": "object"}}},
                                    "required": ["items"],
                                },
                            },
                            "required": ["shop", "budget_gbp", "shopping_list"],
                        }
                    },
                }
            },
        ]
    }


def _build_shopping_list(meal_plan_payload: dict[str, Any], state: ToolExecutionState) -> dict[str, Any]:
    meal_plan = MealPlan.model_validate(meal_plan_payload)
    grouped: dict[tuple[str, str, str], float] = defaultdict(float)
    labels: dict[tuple[str, str, str], tuple[str, str, str]] = {}
    for meal in meal_plan.meals:
        for ingredient in meal.ingredients:
            key = (
                ingredient.ingredient.strip().lower(),
                ingredient.unit.strip().lower(),
                ingredient.category.strip().lower(),
            )
            grouped[key] += ingredient.quantity
            labels[key] = (ingredient.ingredient, ingredient.unit, ingredient.category)
    items = [
        ShoppingListItem(
            ingredient=labels[key][0],
            quantity=round(quantity, 2),
            unit=labels[key][1],
            category=labels[key][2],
        )
        for key, quantity in sorted(grouped.items(), key=lambda item: labels[item[0]][2] + labels[item[0]][0])
    ]
    shopping_list = ShoppingList(items=items)
    state.context.meal_plan = meal_plan
    state.context.shopping_list = shopping_list
    return shopping_list.model_dump()


def _estimate_unit_price(category: str) -> float:
    category_prices = {
        "meat": 4.5,
        "fish": 5.0,
        "produce": 1.5,
        "pantry": 1.8,
        "frozen": 2.2,
        "bakery": 1.7,
    }
    return category_prices.get(category.strip().lower(), 2.0)


def _estimate_purchase_quantity(quantity: float, unit: str) -> int:
    normalized = unit.strip().lower()
    if normalized in {"g", "gram", "grams", "ml"}:
        return max(1, math.ceil(quantity / 500))
    if normalized in {"kg", "kilogram", "kilograms", "l", "litre", "litres"}:
        return max(1, math.ceil(quantity))
    if normalized == "wraps":
        return max(1, math.ceil(quantity / 8))
    if normalized == "fillets":
        return max(1, math.ceil(quantity / 2))
    return max(1, math.ceil(quantity))


def _search_grocery_products(shop: str, query: str) -> dict[str, Any]:
    return {
        "query": query,
        "shop": shop,
        "source_path": "estimate",
        "products": [
            {
                "product_id": f"estimate-{query.lower().replace(' ', '-')}",
                "name": f"{query.title()} (estimated)",
                "price_gbp": 2.0,
                "unit_price": None,
                "size": None,
                "source": "estimate",
            }
        ],
        "count": 1,
    }


def _build_cart(
    shop: str,
    budget_gbp: float,
    shopping_list_payload: dict[str, Any],
    state: ToolExecutionState,
) -> dict[str, Any]:
    shopping_list = ShoppingList.model_validate(shopping_list_payload)
    state.context.shopping_list = shopping_list
    line_items: list[CartLineItem] = []
    notes = [
        "AgentCore runtime is using estimated line prices for fast startup.",
        "Use the local backend for live grocery CLI and browser fallback shopping data.",
    ]
    for item in shopping_list.items:
        qty = _estimate_purchase_quantity(item.quantity, item.unit)
        price = _estimate_unit_price(item.category)
        total = round(price * qty, 2)
        line_items.append(
            CartLineItem(
                ingredient=item.ingredient,
                product_id=f"estimate-{item.ingredient.lower().replace(' ', '-')}",
                name=f"{item.ingredient.title()} (estimated)",
                price_gbp=price,
                qty=qty,
                total_gbp=total,
                source="estimate",
                substitution_note="Estimated price, not a live store match.",
            )
        )
    total_gbp = round(sum(line_item.total_gbp for line_item in line_items), 2)
    if total_gbp > budget_gbp:
        notes.append("Estimated cart total is above budget.")
    cart = CartResult(
        line_items=line_items,
        total_gbp=total_gbp,
        budget_gbp=budget_gbp,
        within_budget=total_gbp <= budget_gbp,
        notes=notes,
    )
    state.context.cart = cart
    return cart.model_dump()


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
        return _search_grocery_products(shop, query)
    if name == "build_cart":
        shop = tool_input.get("shop")
        budget_gbp = tool_input.get("budget_gbp")
        shopping_list_payload = tool_input.get("shopping_list")
        if not isinstance(shop, str) or not isinstance(shopping_list_payload, dict):
            raise ValueError("build_cart requires shop and shopping_list")
        if not isinstance(budget_gbp, (int, float)):
            raise ValueError("build_cart requires budget_gbp")
        return _build_cart(shop, float(budget_gbp), shopping_list_payload, state)
    raise ValueError(f"Unknown tool: {name}")


def tool_result_content(result: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"json": result}]
