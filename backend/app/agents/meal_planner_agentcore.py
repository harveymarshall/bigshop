from __future__ import annotations

from uuid import uuid4

from app.agentcore_runtime import invoke_deployed_agentcore
from app.schemas import BudgetRevisionContext, MealPlan, PlanRequest


class AgentCoreMealPlannerAgent:
    """
    Thin wrapper that uses the deployed AgentCore runtime only for meal planning.

    The local backend remains responsible for:
    - generating the shopping list
    - live grocery CLI / browser price lookup
    - the budget retry loop using actual cart totals
    """

    def plan(
        self,
        request: PlanRequest,
        revision: BudgetRevisionContext | None = None,
    ) -> tuple[MealPlan, str]:
        runtime_session_id = f"local-{uuid4()}"
        payload = request.model_copy()
        payload.planner_only = True
        payload.budget_revision_context = revision

        result = invoke_deployed_agentcore(payload, runtime_session_id=runtime_session_id)
        return result.meal_plan, result.provider

