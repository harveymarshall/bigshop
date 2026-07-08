from __future__ import annotations

from collections import defaultdict

from app.schemas import MealPlan, ShoppingList, ShoppingListItem


def _merge_key(ingredient: str, unit: str, category: str) -> tuple[str, str, str]:
    return ingredient.strip().lower(), unit.strip().lower(), category.strip().lower()


class ShoppingListAgent:
    def build(self, meal_plan: MealPlan) -> ShoppingList:
        grouped: dict[tuple[str, str, str], float] = defaultdict(float)
        labels: dict[tuple[str, str, str], tuple[str, str, str]] = {}

        for meal in meal_plan.meals:
            for ingredient in meal.ingredients:
                key = _merge_key(ingredient.ingredient, ingredient.unit, ingredient.category)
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

