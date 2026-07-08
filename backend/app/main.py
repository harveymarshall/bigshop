from __future__ import annotations

import os
from uuid import uuid4

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.agentcore_runtime import deployed_agentcore_runtime_arn, use_deployed_agentcore
from app.agents.supervisor import compile_graph
from app.schemas import PlanRequest, PlanResult
from app.tools.grocery_cli import diagnose_cli


app = FastAPI(title="Bigshop Meal Shop Agent", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

graph = compile_graph()


@app.get("/api/health")
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/tooling/health")
def tooling_health() -> dict[str, object]:
    shops = ("tesco", "sainsburys")
    cli_status = {shop: diagnose_cli(shop) for shop in shops}
    using_agentcore = use_deployed_agentcore()
    return {
        "grocery_cli": cli_status,
        "browser_enabled": os.getenv("ENABLE_AGENTCORE_BROWSER", "false").lower() in {"1", "true", "yes"},
        "require_live_grocery": os.getenv("REQUIRE_LIVE_GROCERY", "false").lower() in {"1", "true", "yes"},
        "planner_mode": "agentcore" if using_agentcore else "local",
        "agentcore_runtime_configured": bool(deployed_agentcore_runtime_arn()),
    }


@app.post("/api/plan", response_model=PlanResult)
def create_plan(request: PlanRequest) -> PlanResult:
    thread_id = f"local-{uuid4()}"
    try:
        state = graph.invoke(
            {"request": request},
            config={"configurable": {"thread_id": thread_id}},
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise
    return PlanResult(
        meal_plan=state["meal_plan"],
        shopping_list=state["shopping_list"],
        cart=state["cart"],
        provider=state.get("provider", "demo"),
        budget_fit=state.get("budget_fit"),
    )

