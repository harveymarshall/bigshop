from __future__ import annotations

import json
import math
import os
import re
from collections import defaultdict
from typing import Sequence

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from schemas import (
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

DEFAULT_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "google.gemma-3-27b-it")
DEFAULT_REGION = os.getenv("AWS_REGION", "us-east-1")

app = BedrockAgentCoreApp()


def _require_bedrock() -> bool:
    return os.getenv("REQUIRE_BEDROCK", "false").lower() in {"1", "true", "yes"}


def _preferences_text(preferences: Sequence[str]) -> str:
    if not preferences:
        return "No dietary restrictions were provided."
    return f"Dietary preferences: {', '.join(preferences)}."


def _build_demo_meal_plan(request: PlanRequest) -> MealPlan:
    templates = [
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
    ]
    estimated_per_meal = round((request.budget_gbp * 0.7) / request.days, 2)
    meals: list[MealPlanItem] = []
    for day in range(1, request.days + 1):
        name, ingredients = templates[(day - 1) % len(templates)]
        meals.append(
            MealPlanItem(
                day=day,
                meal_type="dinner",
                name=name,
                servings=request.num_people,
                estimated_cost_gbp=estimated_per_meal,
                ingredients=ingredients,
            )
        )
    return MealPlan(meals=meals)


def _llm():
    import boto3

    return boto3.client("bedrock-runtime", region_name=DEFAULT_REGION)


def _extract_json_object(raw_text: str) -> dict:
    match = re.search(r"\{.*\}", raw_text, re.DOTALL)
    if not match:
        raise ValueError("Model response did not contain JSON")
    return json.loads(match.group(0))


def _build_meal_plan(request: PlanRequest) -> tuple[MealPlan, str]:
    budget_target = round(request.budget_gbp * 0.7, 2)
    prompt = f"""
You are a meal planning assistant for UK supermarket shoppers.
Create a {request.days}-day dinner plan for {request.num_people} people.
Target ingredient spend of no more than {budget_target} GBP.
{_preferences_text(request.dietary_preferences)}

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
- meals MUST contain exactly {request.days} items (days 1..{request.days})
- each meal MUST include 3 to 6 ingredients
- prefer Tesco/Sainsbury's-friendly ingredients
"""
    try:
        response = _llm().converse(
            modelId=DEFAULT_MODEL_ID,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"temperature": 0.2, "maxTokens": 4096},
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
    meal_plan, provider = _build_meal_plan(request)
    shopping_list = _build_shopping_list(meal_plan)
    cart = _build_cart(request, shopping_list)
    return PlanResult(
        meal_plan=meal_plan,
        shopping_list=shopping_list,
        cart=cart,
        provider=provider,
    ).model_dump()


if __name__ == "__main__":
    app.run()
