from __future__ import annotations

from functools import lru_cache
from uuid import uuid4

from bedrock_agentcore.runtime import BedrockAgentCoreApp


app = BedrockAgentCoreApp()


@lru_cache(maxsize=1)
def _graph():
    # Import lazily to reduce cold-start time in AgentCore.
    from app.agents.supervisor import compile_graph

    return compile_graph()


@app.entrypoint
def invoke(payload: dict, context: dict) -> dict:
    thread_id = "agentcore-session"
    if isinstance(context, dict):
        thread_id = str(context.get("session_id") or context.get("request_id") or thread_id)
    else:
        thread_id = f"agentcore-{uuid4()}"
    return _graph().invoke(
        {"request": payload},
        config={"configurable": {"thread_id": thread_id}},
    )

