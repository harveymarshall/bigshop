from __future__ import annotations

import os

from fastapi.testclient import TestClient

from app import main
from app.agents import runner


def setup_function() -> None:
    runner.get_agent_runner.cache_clear()
    os.environ["USE_DEPLOYED_AGENTCORE"] = "false"


client = TestClient(main.app)


def test_healthcheck() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_plan_endpoint_returns_structured_payload() -> None:
    response = client.post(
        "/api/plan",
        json={
            "budget_gbp": 80,
            "num_people": 4,
            "shop": "tesco",
            "dietary_preferences": ["high protein"],
            "days": 7,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] in {"bedrock", "demo"}
    assert len(payload["meal_plan"]["meals"]) == 7
    assert {meal["meal_type"] for meal in payload["meal_plan"]["meals"]} == {"dinner"}
    assert payload["shopping_list"]["items"]
    assert "within_budget" in payload["cart"]
    assert payload["budget_fit"]["status"] in {"within_budget", "closest_match"}


def test_plan_endpoint_supports_multiple_meal_types() -> None:
    response = client.post(
        "/api/plan",
        json={
            "budget_gbp": 80,
            "num_people": 4,
            "shop": "tesco",
            "dietary_preferences": ["high protein"],
            "days": 2,
            "meal_types": ["breakfast", "dinner"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    meals = payload["meal_plan"]["meals"]
    assert len(meals) == 4
    assert {meal["meal_type"] for meal in meals} == {"breakfast", "dinner"}
    assert sorted(meal["day"] for meal in meals).count(1) == 2
    assert sorted(meal["day"] for meal in meals).count(2) == 2


def test_plan_endpoint_repeats_breakfasts_across_days() -> None:
    response = client.post(
        "/api/plan",
        json={
            "budget_gbp": 80,
            "num_people": 4,
            "shop": "tesco",
            "dietary_preferences": [],
            "days": 6,
            "meal_types": ["breakfast", "dinner"],
            "repeat_breakfasts": True,
            "breakfast_repeat_count": 3,
        },
    )

    assert response.status_code == 200
    breakfasts = [
        meal for meal in response.json()["meal_plan"]["meals"] if meal["meal_type"] == "breakfast"
    ]
    assert len(breakfasts) == 6
    assert breakfasts[0]["name"] == breakfasts[1]["name"] == breakfasts[2]["name"]
    assert breakfasts[3]["name"] == breakfasts[4]["name"] == breakfasts[5]["name"]


def test_plan_endpoint_repeats_lunches_independently() -> None:
    response = client.post(
        "/api/plan",
        json={
            "budget_gbp": 80,
            "num_people": 4,
            "shop": "tesco",
            "dietary_preferences": [],
            "days": 4,
            "meal_types": ["lunch", "dinner"],
            "repeat_lunches": True,
            "lunch_repeat_count": 2,
        },
    )

    assert response.status_code == 200
    lunches = [meal for meal in response.json()["meal_plan"]["meals"] if meal["meal_type"] == "lunch"]
    assert len(lunches) == 4
    assert lunches[0]["name"] == lunches[1]["name"]
    assert lunches[2]["name"] == lunches[3]["name"]
