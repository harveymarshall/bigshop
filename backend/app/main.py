from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.supervisor import compile_graph
from app.schemas import PlanRequest, PlanResult


app = FastAPI(title="Bigshop Meal Shop Agent", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

graph = compile_graph()


@app.get("/api/health")
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/plan", response_model=PlanResult)
def create_plan(request: PlanRequest) -> PlanResult:
    state = graph.invoke(
        {"request": request},
        config={"configurable": {"thread_id": f"local-{uuid4()}"}},
    )
    return PlanResult(
        meal_plan=state["meal_plan"],
        shopping_list=state["shopping_list"],
        cart=state["cart"],
        provider=state.get("provider", "demo"),
    )

