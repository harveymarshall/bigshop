from __future__ import annotations

import json

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from meal_shop_agent import run_plan_agent
from schemas import PlanRequest


app = BedrockAgentCoreApp()


def _coerce_payload(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")
    if all(key in payload for key in ("budget_gbp", "num_people", "shop")):
        return payload
    prompt = payload.get("prompt")
    if isinstance(prompt, dict):
        return prompt
    if isinstance(prompt, str):
        parsed = json.loads(prompt)
        if isinstance(parsed, dict):
            return parsed
    return payload


@app.entrypoint
def invoke(payload: dict, context: dict) -> dict:
    _ = context
    request = PlanRequest.model_validate(_coerce_payload(payload))
    return run_plan_agent(request).model_dump()


if __name__ == "__main__":
    app.run()
