from __future__ import annotations

from uuid import uuid4

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from app.agents.runner import run_plan_agent
from app.schemas import PlanRequest


app = BedrockAgentCoreApp()


@app.entrypoint
def invoke(payload: dict, context: dict) -> dict:
    _ = context
    request = PlanRequest.model_validate(payload)
    thread_id = "agentcore-session"
    if isinstance(context, dict):
        thread_id = str(context.get("session_id") or context.get("request_id") or thread_id)
    else:
        thread_id = f"agentcore-{uuid4()}"
    _ = thread_id
    return run_plan_agent(request).model_dump()
