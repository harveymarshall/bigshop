from __future__ import annotations

import json
import math
import os
import re
from collections import defaultdict
from typing import Any, Sequence

from budget_optimizer import (
    budget_fit_from_cart,
    build_revision_context,
    is_better_attempt,
    max_budget_optimization_attempts,
)
from schemas import (
    BudgetRevisionContext,
    CartResult,
    IngredientQuantity,
    MealPlan,
    MealPlanItem,
    PlanRequest,
    PlanResult,
    ShoppingList,
    ShoppingListItem,
)
from tools_registry import (
    ToolContext,
    ToolExecutionState,
    bedrock_tool_config,
    execute_tool,
    tool_result_content,
)

DEFAULT_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "google.gemma-3-27b-it")
DEFAULT_REGION = os.getenv("AWS_REGION", "us-east-1")
MAX_TOOL_ROUNDS = int(os.getenv("AGENT_MAX_TOOL_ROUNDS", "12"))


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
        "dinner": [
            (
                "Vegetable pasta",
                [
                    IngredientQuantity(ingredient="pasta", quantity=500, unit="g", category="pantry"),
                    IngredientQuantity(ingredient="tomato sauce", quantity=700, unit="g", category="pantry"),
                    IngredientQuantity(ingredient="courgettes", quantity=2, unit="whole", category="produce"),
                ],
            )
        ]
    }
    total_slots = request.days * len(request.meal_types)
    estimated_per_meal = round((request.budget_gbp * 0.7) / total_slots, 2)
    meals: list[MealPlanItem] = []
    for meal_type in request.meal_types:
        templates = templates_by_type.get(meal_type, templates_by_type["dinner"])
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


def _revision_text(revision: BudgetRevisionContext) -> str:
    expensive_lines = "\n".join(
        f"- {item.ingredient}: £{item.total_gbp:.2f} ({item.name})"
        for item in revision.top_line_items
    )
    prior_summary = revision.prior_plan_summary or "No prior plan summary available."
    return f"""
You are revising a previous plan because the costed cart is over budget.
Attempt: {revision.attempt}
Weekly budget: £{revision.budget_gbp:.2f}
Previous cart total: £{revision.cart_total_gbp:.2f} (over by £{revision.over_budget_gbp:.2f})

Most expensive cart lines:
{expensive_lines or "- (none provided)"}

Prior plan summary:
{prior_summary}
"""


def _build_agent_prompt(request: PlanRequest, revision: BudgetRevisionContext | None = None) -> str:
    budget_target = round(request.budget_gbp * 0.7, 2)
    revision_block = _revision_text(revision) if revision is not None else ""
    return f"""
You are a UK meal shopping agent with deterministic tools.

Your job:
1. Design a {request.days}-day meal plan for {request.num_people} people at {request.shop}.
2. Call build_shopping_list with your meal_plan JSON.
3. Optionally call search_grocery_products to inspect prices.
4. Call build_cart with shop={request.shop}, budget_gbp={request.budget_gbp}, and the shopping_list from step 2.

Meal types each day: {_meal_types_text(request.meal_types)}
{_repeat_rules_text(request)}
Target ingredient spend: no more than {budget_target} GBP.
{_preferences_text(request.dietary_preferences)}
{revision_block}

Meal plan requirements:
- exactly {request.days * len(request.meal_types)} meals
- each meal must include 3 to 6 ingredients
- always use the tools for shopping list and cart pricing
"""


def _llm():
    import boto3

    return boto3.client("bedrock-runtime", region_name=DEFAULT_REGION)


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", raw_text, re.DOTALL)
    if not match:
        raise ValueError("Model response did not contain JSON")
    return json.loads(match.group(0))


def _build_meal_plan(request: PlanRequest, revision: BudgetRevisionContext | None = None) -> tuple[MealPlan, str]:
    budget_target = round(request.budget_gbp * 0.7, 2)
    revision_block = _revision_text(revision) if revision is not None else ""
    prompt = f"""
You are a meal planning assistant for UK supermarket shoppers.
Create a {request.days}-day meal plan for {request.num_people} people.
Include these meal types for each day: {_meal_types_text(request.meal_types)}.
{_repeat_rules_text(request)}
Target ingredient spend of no more than {budget_target} GBP.
{_preferences_text(request.dietary_preferences)}
{revision_block}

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
        {{"ingredient": "pasta", "quantity": 500, "unit": "g", "category": "pantry"}}
      ]
    }}
  ]
}}
"""
    try:
        item_count = request.days * max(1, len(request.meal_types))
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
            raise ValueError("Model returned an empty meal plan")
        return meal_plan, "bedrock"
    except Exception as exc:
        if _require_bedrock():
            raise RuntimeError(
                f"Bedrock planning failed for model {DEFAULT_MODEL_ID} in region {DEFAULT_REGION}"
            ) from exc
        return _build_demo_meal_plan(request), "demo"


def _run_deterministic_pipeline(request: PlanRequest, meal_plan: MealPlan) -> ToolExecutionState:
    state = ToolExecutionState(context=ToolContext(request=request))
    execute_tool("build_shopping_list", {"meal_plan": meal_plan.model_dump()}, state)
    if state.context.shopping_list is not None:
        execute_tool(
            "build_cart",
            {
                "shop": request.shop,
                "budget_gbp": request.budget_gbp,
                "shopping_list": state.context.shopping_list.model_dump(),
            },
            state,
        )
    return state


def _run_tool_loop(
    request: PlanRequest,
    revision: BudgetRevisionContext | None,
) -> tuple[ToolExecutionState, str]:
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": [{"text": _build_agent_prompt(request, revision)}]}
    ]
    state = ToolExecutionState(context=ToolContext(request=request))
    provider = "bedrock"

    for _ in range(MAX_TOOL_ROUNDS):
        response = _llm().converse(
            modelId=DEFAULT_MODEL_ID,
            messages=messages,
            toolConfig=bedrock_tool_config(),
            inferenceConfig={"temperature": 0.2, "maxTokens": 4096},
        )
        output_message = response["output"]["message"]
        messages.append(output_message)

        tool_uses = [
            block["toolUse"]
            for block in output_message.get("content", [])
            if isinstance(block, dict) and "toolUse" in block
        ]
        if not tool_uses:
            break

        tool_results: list[dict[str, Any]] = []
        for tool_use in tool_uses:
            tool_use_id = tool_use["toolUseId"]
            tool_name = tool_use["name"]
            tool_input = tool_use.get("input") or {}
            try:
                result = execute_tool(tool_name, tool_input, state)
                tool_results.append(
                    {
                        "toolResult": {
                            "toolUseId": tool_use_id,
                            "content": tool_result_content(result),
                            "status": "success",
                        }
                    }
                )
            except Exception as exc:
                tool_results.append(
                    {
                        "toolResult": {
                            "toolUseId": tool_use_id,
                            "content": [{"text": str(exc)}],
                            "status": "error",
                        }
                    }
                )
        messages.append({"role": "user", "content": tool_results})
        if state.context.cart is not None:
            break

    return state, provider


def _attempt(
    request: PlanRequest,
    revision: BudgetRevisionContext | None,
) -> tuple[MealPlan, str, ToolExecutionState]:
    try:
        state, provider = _run_tool_loop(request, revision)
    except Exception:
        if _require_bedrock():
            raise
        meal_plan = _build_demo_meal_plan(request)
        state = _run_deterministic_pipeline(request, meal_plan)
        return meal_plan, "demo", state

    if state.context.meal_plan is None or state.context.shopping_list is None or state.context.cart is None:
        meal_plan, provider = _build_meal_plan(request, revision=revision)
        state = _run_deterministic_pipeline(request, meal_plan)
        return meal_plan, provider, state

    return state.context.meal_plan, provider, state


def run_plan_agent(request: PlanRequest) -> PlanResult:
    max_attempts = max_budget_optimization_attempts()
    revision: BudgetRevisionContext | None = None
    best_meal_plan: MealPlan | None = None
    best_state: ToolExecutionState | None = None
    provider = "demo"
    attempts_used = 0

    for attempt in range(1, max_attempts + 1):
        attempts_used = attempt
        meal_plan, provider, state = _attempt(request, revision)
        cart = state.context.cart
        shopping_list = state.context.shopping_list
        if cart is None or shopping_list is None:
            raise RuntimeError("Agent did not produce a shopping list and cart.")

        if is_better_attempt(cart, best_state.context.cart if best_state else None, request.budget_gbp):
            best_meal_plan = meal_plan
            best_state = state

        if cart.within_budget:
            best_meal_plan = meal_plan
            best_state = state
            break

        if attempt < max_attempts:
            revision = build_revision_context(
                request=request,
                cart=cart,
                meal_plan=meal_plan,
                attempt=attempt + 1,
            )

    if best_meal_plan is None or best_state is None:
        raise RuntimeError("Agent failed to produce a meal plan.")

    final_cart = best_state.context.cart
    final_shopping_list = best_state.context.shopping_list
    if final_cart is None or final_shopping_list is None:
        raise RuntimeError("Agent did not produce a shopping list and cart.")

    return PlanResult(
        meal_plan=best_meal_plan,
        shopping_list=final_shopping_list,
        cart=final_cart,
        provider=provider,
        budget_fit=budget_fit_from_cart(
            final_cart,
            attempts=attempts_used,
            requires_approval=(not final_cart.within_budget and attempts_used >= max_attempts),
        ),
    )
