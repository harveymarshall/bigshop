from __future__ import annotations

import json
import os
import re
from typing import Sequence

from app.schemas import IngredientQuantity, MealPlan, MealPlanItem, MealType, PlanRequest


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
    estimated_per_meal = round((request.budget_gbp * 0.7) / (request.days * len(request.meal_types)), 2)
    meals = []
    for day in range(1, request.days + 1):
        for meal_type_index, meal_type in enumerate(request.meal_types):
            templates = templates_by_type[meal_type]
            name, ingredients = templates[(day + meal_type_index - 1) % len(templates)]
            meals.append(
                MealPlanItem(
                    day=day,
                    meal_type=meal_type,
                    name=name,
                    servings=request.num_people,
                    estimated_cost_gbp=estimated_per_meal,
                    ingredients=ingredients,
                )
            )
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

    def plan(self, request: PlanRequest) -> tuple[MealPlan, str]:
        budget_target = round(request.budget_gbp * 0.7, 2)
        prompt = f"""
You are a meal planning assistant for UK supermarket shoppers.
Create a {request.days}-day meal plan for {request.num_people} people.
Include these meal types for each day: {_meal_types_text(request.meal_types)}.
Target ingredient spend of no more than {budget_target} GBP.
{_preferences_text(request.dietary_preferences)}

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

