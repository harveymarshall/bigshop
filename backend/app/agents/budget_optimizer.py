from __future__ import annotations

import os

from app.schemas import (
    BudgetFit,
    BudgetLineItemSummary,
    BudgetRevisionContext,
    CartResult,
    MealPlan,
    PlanRequest,
)


def max_budget_optimization_attempts() -> int:
    raw = os.getenv("BUDGET_OPTIMIZATION_MAX_ATTEMPTS", "3").strip()
    try:
        value = int(raw)
    except ValueError:
        return 3
    return max(1, min(value, 10))


def over_budget_amount(budget_gbp: float, total_gbp: float) -> float:
    return round(max(0.0, total_gbp - budget_gbp), 2)


def plan_summary(meal_plan: MealPlan, max_meals: int = 8) -> str:
    meals = meal_plan.meals[:max_meals]
    if not meals:
        return "No meals were returned."
    parts = [f"Day {meal.day} {meal.meal_type}: {meal.name}" for meal in meals]
    if len(meal_plan.meals) > len(meals):
        parts.append(f"... and {len(meal_plan.meals) - len(meals)} more meals.")
    return "\n".join(parts)


def build_revision_context(
    request: PlanRequest,
    cart: CartResult,
    meal_plan: MealPlan,
    attempt: int,
    top_n: int = 5,
) -> BudgetRevisionContext:
    sorted_lines = sorted(cart.line_items, key=lambda item: item.total_gbp, reverse=True)
    top_lines = [
        BudgetLineItemSummary(ingredient=item.ingredient, name=item.name, total_gbp=item.total_gbp)
        for item in sorted_lines[:top_n]
    ]
    return BudgetRevisionContext(
        attempt=attempt,
        budget_gbp=request.budget_gbp,
        cart_total_gbp=cart.total_gbp,
        over_budget_gbp=over_budget_amount(request.budget_gbp, cart.total_gbp),
        top_line_items=top_lines,
        prior_plan_summary=plan_summary(meal_plan),
    )


def is_better_attempt(candidate: CartResult, best: CartResult | None, budget_gbp: float) -> bool:
    if best is None:
        return True

    candidate_within = candidate.total_gbp <= budget_gbp
    best_within = best.total_gbp <= budget_gbp

    if candidate_within and not best_within:
        return True
    if not candidate_within and best_within:
        return False

    if candidate_within and best_within:
        # Closer to budget is better, without going over.
        return candidate.total_gbp > best.total_gbp

    # Both over: lower total is better.
    return candidate.total_gbp < best.total_gbp


def budget_fit_from_cart(cart: CartResult, attempts: int, requires_approval: bool) -> BudgetFit:
    budget_gbp = cart.budget_gbp
    total_gbp = cart.total_gbp
    within = total_gbp <= budget_gbp
    return BudgetFit(
        status="within_budget" if within else "closest_match",
        attempts=attempts,
        over_budget_gbp=over_budget_amount(budget_gbp, total_gbp),
        requires_user_approval=(requires_approval and not within),
    )

