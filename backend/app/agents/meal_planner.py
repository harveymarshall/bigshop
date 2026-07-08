from __future__ import annotations

import json
import math
import os
import re
from typing import Sequence

from app.schemas import (
    BudgetRevisionContext,
    IngredientQuantity,
    MealPlan,
    MealPlanItem,
    MealType,
    PlanRequest,
)


DEFAULT_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "google.gemma-4-31b")
DEFAULT_REGION = os.getenv("AWS_REGION", "us-east-1")


def _require_bedrock() -> bool:
    return os.getenv("REQUIRE_BEDROCK", "false").lower() in {"1", "true", "yes"}


def _preferences_text(preferences: Sequence[str]) -> str:
    if not preferences:
        return "No dietary restrictions were provided."
    return f"Dietary preferences: {', '.join(preferences)}."


def _meal_types_text(meal_types: Sequence[MealType]) -> str:
    return ", ".join(meal_types)


def _repeat_count_for_type(request: PlanRequest, meal_type: MealType) -> int | None:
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
    meal_type: MealType,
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
    templates_by_type: dict[MealType, list[tuple[str, list[IngredientQuantity]]]] = {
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
                "Salmon rice bowls",
                [
                    IngredientQuantity(ingredient="salmon fillets", quantity=4, unit="fillets", category="fish"),
                    IngredientQuantity(ingredient="rice", quantity=500, unit="g", category="pantry"),
                    IngredientQuantity(ingredient="broccoli", quantity=2, unit="heads", category="produce"),
                ],
            ),
            (
                "Bean tacos",
                [
                    IngredientQuantity(ingredient="tortilla wraps", quantity=8, unit="wraps", category="bakery"),
                    IngredientQuantity(ingredient="black beans", quantity=2, unit="cans", category="pantry"),
                    IngredientQuantity(ingredient="peppers", quantity=3, unit="whole", category="produce"),
                ],
            ),
            (
                "Shepherd's pie",
                [
                    IngredientQuantity(ingredient="beef mince", quantity=750, unit="g", category="meat"),
                    IngredientQuantity(ingredient="potatoes", quantity=1.5, unit="kg", category="produce"),
                    IngredientQuantity(ingredient="frozen peas", quantity=500, unit="g", category="frozen"),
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


class MealPlannerAgent:
    def __init__(self) -> None:
        self.model_id = DEFAULT_MODEL_ID
        self.region = DEFAULT_REGION

    def _llm(self):
        import boto3

        return boto3.client("bedrock-runtime", region_name=self.region)

    def _extract_json_object(self, raw_text: str) -> dict:
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if not match:
            raise ValueError("Model response did not contain JSON")
        return json.loads(match.group(0))

    def plan(self, request: PlanRequest, revision: BudgetRevisionContext | None = None) -> tuple[MealPlan, str]:
        budget_target = round(request.budget_gbp * 0.7, 2)
        revision_text = ""
        if revision is not None:
            expensive_lines = "\n".join(
                f"- {item.ingredient}: £{item.total_gbp:.2f} ({item.name})"
                for item in revision.top_line_items
            )
            prior_summary = revision.prior_plan_summary or "No prior plan summary available."
            revision_text = f"""
You are revising a previous plan because the costed cart is over budget.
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

Return ONLY valid JSON matching this exact shape:
{{
  "meals": [
    {{
      "day": 1,
      "meal_type": "{request.meal_types[0]}",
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
- meals must contain exactly {request.days * len(request.meal_types)} items
- include one entry for each selected meal type on every day 1..{request.days}
- meal_type must be one of: {_meal_types_text(request.meal_types)}
- when breakfast or lunch repetition is requested, reuse the same meal name and ingredients across consecutive days before switching
- reuse ingredients across meals where it helps keep the total cost within budget (shared pantry staples, one protein used in multiple meals, batch-cooked bases)
- minimize the number of unique shopping list items while keeping meals reasonably varied
- each meal must include 3 to 6 ingredients
- prefer ingredients commonly available at Tesco and Sainsbury's
- no markdown, no commentary, no code fences
"""
        try:
            response = self._llm().converse(
                modelId=self.model_id,
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                inferenceConfig={"temperature": 0.2, "maxTokens": 4096},
            )
            content = response["output"]["message"]["content"]
            text = "\n".join(
                block.get("text", "")
                for block in content
                if isinstance(block, dict) and "text" in block
            )
            meal_plan = MealPlan.model_validate(self._extract_json_object(text))
            if not meal_plan.meals:
                raise ValueError("Model returned an empty meal plan")
            return meal_plan, "bedrock"
        except Exception as exc:
            if _require_bedrock():
                raise RuntimeError(
                    f"Bedrock planning failed for model {self.model_id} in region {self.region}"
                ) from exc
            return _build_demo_meal_plan(request), "demo"

