from __future__ import annotations

import json
import math
import os
import re
from collections import defaultdict
from typing import Sequence

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from schemas import (
    BudgetRevisionContext,
    CartLineItem,
    CartResult,
    IngredientQuantity,
    MealPlan,
    MealPlanItem,
    PlanRequest,
    PlanResult,
    ShoppingList,
    ShoppingListItem,
)
from budget_optimizer import (
    budget_fit_from_cart,
    build_revision_context,
    is_better_attempt,
    max_budget_optimization_attempts,
)

DEFAULT_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "google.gemma-3-27b-it")
DEFAULT_REGION = os.getenv("AWS_REGION", "us-east-1")

app = BedrockAgentCoreApp()


def _require_bedrock() -> bool:
    return os.getenv("REQUIRE_BEDROCK", "false").lower() in {"1", "true", "yes"}


def _preferences_text(preferences: Sequence[str]) -> str:
    if not preferences:
        return "No dietary restrictions were provided."
    return f"Dietary preferences: {', '.join(preferences)}."


def _meal_types_text(meal_types: Sequence[str]) -> str:
    return ", ".join(meal_types)


def _repeat_count_for_type(request: PlanRequest, meal_type: str) -> int | None:
    if meal_type == "breakfast" and request.repeat_breakfasts and "breakfast" in request.meal_types:
        return request.breakfast_repeat_count
    if meal_type == "lunch" and request.repeat_lunches and "lunch" in request.meal_types:
        return request.lunch_repeat_count
    return None


def _unique_meal_count(days: int, repeat_count: int | None) -> int:
    if repeat_count is None:
        return days
    return math.ceil(days / repeat_count)


def _repeat_rules_text(request: PlanRequest) -> str:
    rules: list[str] = []
    if request.repeat_breakfasts and "breakfast" in request.meal_types:
        rules.append(
            f"Repeat each breakfast meal for {request.breakfast_repeat_count} consecutive days before switching."
        )
    if request.repeat_lunches and "lunch" in request.meal_types:
        rules.append(
            f"Repeat each lunch meal for {request.lunch_repeat_count} consecutive days before switching."
        )
    if not rules:
        return "Do not repeat meals unless they naturally fit leftovers; dinners should be unique each day."
    rules.append("Dinners should remain unique for each day.")
    return " ".join(rules)


def _expand_meals_for_type(
    unique_meals: list[MealPlanItem],
    meal_type: str,
    request: PlanRequest,
) -> list[MealPlanItem]:
    repeat_count = _repeat_count_for_type(request, meal_type)
    expanded: list[MealPlanItem] = []
    for day in range(1, request.days + 1):
        if repeat_count is None:
            meal_index = day - 1
        else:
            meal_index = (day - 1) // repeat_count
        source = unique_meals[meal_index % len(unique_meals)]
        expanded.append(
            MealPlanItem(
                day=day,
                meal_type=meal_type,
                name=source.name,
                servings=request.num_people,
                estimated_cost_gbp=source.estimated_cost_gbp,
                ingredients=source.ingredients,
            )
        )
    return expanded


def _build_demo_meal_plan(request: PlanRequest) -> MealPlan:
    templates_by_type: dict[str, list[tuple[str, list[IngredientQuantity]]]] = {
        "breakfast": [
            (
                "Greek yogurt with berries",
                [
                    IngredientQuantity(ingredient="greek yogurt", quantity=500, unit="g", category="dairy"),
                    IngredientQuantity(ingredient="berries", quantity=300, unit="g", category="produce"),
                    IngredientQuantity(ingredient="granola", quantity=250, unit="g", category="pantry"),
                ],
            ),
            (
                "Porridge with banana",
                [
                    IngredientQuantity(ingredient="oats", quantity=500, unit="g", category="pantry"),
                    IngredientQuantity(ingredient="milk", quantity=1, unit="l", category="dairy"),
                    IngredientQuantity(ingredient="bananas", quantity=6, unit="whole", category="produce"),
                ],
            ),
        ],
        "lunch": [
            (
                "Chicken wraps",
                [
                    IngredientQuantity(ingredient="tortilla wraps", quantity=6, unit="wraps", category="bakery"),
                    IngredientQuantity(ingredient="chicken breast", quantity=400, unit="g", category="meat"),
                    IngredientQuantity(ingredient="lettuce", quantity=1, unit="whole", category="produce"),
                ],
            ),
            (
                "Tomato soup and toasties",
                [
                    IngredientQuantity(ingredient="tomato soup", quantity=2, unit="cans", category="pantry"),
                    IngredientQuantity(ingredient="bread", quantity=1, unit="loaf", category="bakery"),
                    IngredientQuantity(ingredient="cheddar", quantity=250, unit="g", category="dairy"),
                ],
            ),
        ],
        "dinner": [
            (
                "Roast chicken trays",
                [
                    IngredientQuantity(ingredient="chicken thighs", quantity=1.0, unit="kg", category="meat"),
                    IngredientQuantity(ingredient="potatoes", quantity=1.2, unit="kg", category="produce"),
                    IngredientQuantity(ingredient="carrots", quantity=0.8, unit="kg", category="produce"),
                ],
            ),
            (
                "Vegetable pasta",
                [
                    IngredientQuantity(ingredient="pasta", quantity=500, unit="g", category="pantry"),
                    IngredientQuantity(ingredient="tomato sauce", quantity=700, unit="g", category="pantry"),
                    IngredientQuantity(ingredient="courgettes", quantity=2, unit="whole", category="produce"),
                ],
            ),
            (
                "Turkey chilli",
                [
                    IngredientQuantity(ingredient="turkey mince", quantity=750, unit="g", category="meat"),
                    IngredientQuantity(ingredient="kidney beans", quantity=2, unit="cans", category="pantry"),
                    IngredientQuantity(ingredient="rice", quantity=500, unit="g", category="pantry"),
                ],
            ),
            (
                "Coconut lentil curry",
                [
                    IngredientQuantity(ingredient="red lentils", quantity=500, unit="g", category="pantry"),
                    IngredientQuantity(ingredient="coconut milk", quantity=2, unit="cans", category="pantry"),
                    IngredientQuantity(ingredient="spinach", quantity=300, unit="g", category="produce"),
                ],
            ),
        ],
    }
    total_slots = request.days * len(request.meal_types)
    estimated_per_meal = round((request.budget_gbp * 0.7) / total_slots, 2)
    meals: list[MealPlanItem] = []
    for meal_type in request.meal_types:
        templates = templates_by_type[meal_type]
        repeat_count = _repeat_count_for_type(request, meal_type)
        unique_count = _unique_meal_count(request.days, repeat_count)
        unique_meals: list[MealPlanItem] = []
        for index in range(unique_count):
            name, ingredients = templates[index % len(templates)]
            unique_meals.append(
                MealPlanItem(
                    day=index + 1,
                    meal_type=meal_type,
                    name=name,
                    servings=request.num_people,
                    estimated_cost_gbp=estimated_per_meal,
                    ingredients=ingredients,
                )
            )
        meals.extend(_expand_meals_for_type(unique_meals, meal_type, request))
    meals.sort(key=lambda meal: (meal.day, request.meal_types.index(meal.meal_type)))
    return MealPlan(meals=meals)


def _llm():
    import boto3

    return boto3.client("bedrock-runtime", region_name=DEFAULT_REGION)


def _extract_json_object(raw_text: str) -> dict:
    match = re.search(r"\{.*\}", raw_text, re.DOTALL)
    if not match:
        raise ValueError("Model response did not contain JSON")
    return json.loads(match.group(0))


def _build_meal_plan(request: PlanRequest, revision: BudgetRevisionContext | None = None) -> tuple[MealPlan, str]:
    budget_target = round(request.budget_gbp * 0.7, 2)
    revision_text = ""
    if revision is not None:
        expensive_lines = "\n".join(
            f"- {item.ingredient}: £{item.total_gbp:.2f} ({item.name})"
            for item in revision.top_line_items
        )
        prior_summary = revision.prior_plan_summary or "No prior plan summary available."
        revision_text = f"""
You are revising a previous plan because the estimated cart is over budget.
Attempt: {revision.attempt}
Weekly budget: £{revision.budget_gbp:.2f}
Previous cart total: £{revision.cart_total_gbp:.2f} (over by £{revision.over_budget_gbp:.2f})

Most expensive cart lines:
{expensive_lines or "- (none provided)"}

Prior plan summary:
{prior_summary}

Revise the plan to reduce total cost by increasing ingredient reuse across meals and swapping expensive ingredients for cheaper alternatives.
Keep the same meal_types per day and preserve repetition rules if they are enabled.
"""
    prompt = f"""
You are a meal planning assistant for UK supermarket shoppers.
Create a {request.days}-day meal plan for {request.num_people} people.
Include these meal types for each day: {_meal_types_text(request.meal_types)}.
{_repeat_rules_text(request)}
Target ingredient spend of no more than {budget_target} GBP.
{_preferences_text(request.dietary_preferences)}
{revision_text}

Return ONLY valid JSON matching this shape (no markdown, no commentary):
{{
  "meals": [
    {{
      "day": 1,
      "meal_type": "dinner",
      "name": "Vegetable pasta",
      "servings": {request.num_people},
      "estimated_cost_gbp": 4.5,
      "ingredients": [
        {{"ingredient": "pasta", "quantity": 500, "unit": "g", "category": "pantry"}},
        {{"ingredient": "tomato sauce", "quantity": 700, "unit": "g", "category": "pantry"}},
        {{"ingredient": "courgettes", "quantity": 2, "unit": "whole", "category": "produce"}}
      ]
    }}
  ]
}}

Requirements:
- meals MUST contain exactly {request.days * len(request.meal_types)} items
- include one entry for each selected meal type on every day 1..{request.days}
- meal_type must be one of: {_meal_types_text(request.meal_types)}
- when breakfast or lunch repetition is requested, reuse the same meal name and ingredients across consecutive days before switching
- each meal MUST include 3 to 6 ingredients
- prefer Tesco/Sainsbury's-friendly ingredients
- reuse ingredients across meals where it helps keep the total cost within budget (shared pantry staples, one protein used in multiple meals, batch-cooked bases)
- minimize the number of unique shopping list items while keeping meals reasonably varied
"""
    try:
        # Limit maxTokens to avoid long Bedrock responses and AgentCore read timeouts.
        item_count = request.days * max(1, len(getattr(request, "meal_types", ["dinner"])))
        max_tokens = 2048 if item_count <= 21 else 4096
        response = _llm().converse(
            modelId=DEFAULT_MODEL_ID,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"temperature": 0.2, "maxTokens": max_tokens},
        )
        content = response["output"]["message"]["content"]
        text = "\n".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and "text" in block
        )
        meal_plan = MealPlan.model_validate(_extract_json_object(text))
        if not meal_plan.meals:
            raise ValueError(f"Model returned an empty meal plan. Raw response: {text[:500]}")
        return meal_plan, "bedrock"
    except Exception as exc:
        if _require_bedrock():
            raise RuntimeError(
                f"Bedrock planning failed for model {DEFAULT_MODEL_ID} in region {DEFAULT_REGION}"
            ) from exc
        return _build_demo_meal_plan(request), "demo"


def _build_shopping_list(meal_plan: MealPlan) -> ShoppingList:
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
    return ShoppingList(items=items)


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


def _build_cart(request: PlanRequest, shopping_list: ShoppingList) -> CartResult:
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

    total_gbp = round(sum(item.total_gbp for item in line_items), 2)
    if total_gbp > request.budget_gbp:
        notes.append("Estimated cart total is above budget.")
    return CartResult(
        line_items=line_items,
        total_gbp=total_gbp,
        budget_gbp=request.budget_gbp,
        within_budget=total_gbp <= request.budget_gbp,
        notes=notes,
    )


def _coerce_payload(payload: dict) -> dict:
    """AgentCore CLI wraps structured JSON under {"prompt": "..."}; unwrap it."""
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")

    if all(key in payload for key in ("budget_gbp", "num_people", "shop")):
        return payload

    prompt = payload.get("prompt")
    if isinstance(prompt, dict):
        return prompt
    if isinstance(prompt, str):
        try:
            parsed = json.loads(prompt)
        except json.JSONDecodeError as exc:
            raise ValueError("prompt must be valid JSON for PlanRequest") from exc
        if isinstance(parsed, dict):
            return parsed

    return payload


@app.entrypoint
def invoke(payload: dict, context: dict) -> dict:
    _ = context
    request = PlanRequest.model_validate(_coerce_payload(payload))
    planner_only = getattr(request, "planner_only", False)

    if planner_only:
        revision = getattr(request, "budget_revision_context", None)
        meal_plan, provider = _build_meal_plan(request, revision=revision)
        shopping_list = _build_shopping_list(meal_plan)
        cart = _build_cart(request, shopping_list)
        budget_fit = budget_fit_from_cart(cart, attempts=1, requires_approval=False)
        return PlanResult(
            meal_plan=meal_plan,
            shopping_list=shopping_list,
            cart=cart,
            provider=provider,
            budget_fit=budget_fit,
        ).model_dump()

    max_attempts = max_budget_optimization_attempts()
    revision: BudgetRevisionContext | None = None
    best_meal_plan: MealPlan | None = None
    best_shopping_list: ShoppingList | None = None
    best_cart: CartResult | None = None
    provider = "demo"

    attempts_used = 0
    for attempt in range(1, max_attempts + 1):
        attempts_used = attempt
        meal_plan, provider = _build_meal_plan(request, revision=revision)
        shopping_list = _build_shopping_list(meal_plan)
        cart = _build_cart(request, shopping_list)

        if is_better_attempt(cart, best_cart, request.budget_gbp):
            best_meal_plan = meal_plan
            best_shopping_list = shopping_list
            best_cart = cart

        if cart.within_budget:
            best_meal_plan = meal_plan
            best_shopping_list = shopping_list
            best_cart = cart
            break

        if attempt < max_attempts:
            revision = build_revision_context(
                request=request,
                cart=cart,
                meal_plan=meal_plan,
                attempt=attempt + 1,
            )

    if best_meal_plan is None or best_shopping_list is None or best_cart is None:
        best_meal_plan, provider = _build_meal_plan(request, revision=None)
        best_shopping_list = _build_shopping_list(best_meal_plan)
        best_cart = _build_cart(request, best_shopping_list)

    budget_fit = budget_fit_from_cart(
        best_cart,
        attempts=attempts_used,
        requires_approval=(not best_cart.within_budget and attempts_used >= max_attempts),
    )
    return PlanResult(
        meal_plan=best_meal_plan,
        shopping_list=best_shopping_list,
        cart=best_cart,
        provider=provider,
        budget_fit=budget_fit,
    ).model_dump()


if __name__ == "__main__":
    app.run()
