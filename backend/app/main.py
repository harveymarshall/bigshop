from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.agentcore_runtime import deployed_agentcore_runtime_arn, use_deployed_agentcore
from app.agents.runner import run_plan_agent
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
    try:
        return run_plan_agent(request)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
