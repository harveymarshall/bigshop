from __future__ import annotations

import os
from typing import Sequence

from langchain_aws import ChatBedrockConverse

from app.schemas import IngredientQuantity, MealPlan, MealPlanItem, PlanRequest


DEFAULT_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-5-sonnet-20240620-v1:0")
DEFAULT_REGION = os.getenv("AWS_REGION", "eu-central-1")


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
    ]
    estimated_per_meal = round((request.budget_gbp * 0.7) / request.days, 2)
    meals = []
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


class MealPlannerAgent:
    def __init__(self) -> None:
        self.model_id = DEFAULT_MODEL_ID
        self.region = DEFAULT_REGION

    def _llm(self) -> ChatBedrockConverse | None:
        if not os.getenv("AWS_ACCESS_KEY_ID") and not os.getenv("AWS_PROFILE"):
            return None
        return ChatBedrockConverse(
            model=self.model_id,
            region_name=self.region,
            temperature=0.2,
        )

    def plan(self, request: PlanRequest) -> tuple[MealPlan, str]:
        llm = self._llm()
        if llm is None:
            return _build_demo_meal_plan(request), "demo"

        structured_llm = llm.with_structured_output(MealPlan)
        budget_target = round(request.budget_gbp * 0.7, 2)
        prompt = f"""
You are a meal planning assistant for UK supermarket shoppers.
Create a {request.days}-day dinner plan for {request.num_people} people.
Target ingredient spend of no more than {budget_target} GBP.
{_preferences_text(request.dietary_preferences)}

Return strictly structured JSON for MealPlan.
Every meal must include:
- a realistic dinner name
- servings matching the party size
- estimated_cost_gbp
- 3 to 6 ingredients with quantity, unit, and category

Prefer ingredients commonly available at Tesco and Sainsbury's.
"""
        result = structured_llm.invoke(prompt)
        if isinstance(result, MealPlan):
            return result, "bedrock"
        return MealPlan.model_validate(result), "bedrock"

