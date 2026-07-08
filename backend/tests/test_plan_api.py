from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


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
    assert payload["shopping_list"]["items"]
    assert "within_budget" in payload["cart"]

