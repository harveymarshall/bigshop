from __future__ import annotations

from functools import lru_cache
from uuid import uuid4

from app.agentcore_runtime import invoke_deployed_agentcore, use_deployed_agentcore
from app.agents.meal_shop_agent import MealShopAgent
from app.schemas import PlanRequest, PlanResult


class DeployedAgentRunner:
    """Forwards plan requests to a deployed AgentCore runtime."""

    def run(self, request: PlanRequest) -> PlanResult:
        runtime_session_id = f"local-{uuid4()}"
        return invoke_deployed_agentcore(request, runtime_session_id=runtime_session_id)


@lru_cache(maxsize=1)
def get_agent_runner() -> MealShopAgent | DeployedAgentRunner:
    if use_deployed_agentcore():
        return DeployedAgentRunner()
    return MealShopAgent()


def run_plan_agent(request: PlanRequest) -> PlanResult:
    runner = get_agent_runner()
    return runner.run(request)
