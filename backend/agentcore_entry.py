from __future__ import annotations

from uuid import uuid4

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from app.agents.supervisor import compile_graph


app = BedrockAgentCoreApp()
graph = compile_graph()


@app.entrypoint
def invoke(payload: dict, context: dict) -> dict:
    thread_id = "agentcore-session"
    if isinstance(context, dict):
        thread_id = str(context.get("session_id") or context.get("request_id") or thread_id)
    else:
        thread_id = f"agentcore-{uuid4()}"
    return graph.invoke(
        {"request": payload},
        config={"configurable": {"thread_id": thread_id}},
    )

