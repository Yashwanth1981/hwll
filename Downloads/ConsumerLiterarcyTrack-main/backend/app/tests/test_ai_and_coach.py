import pytest
from httpx import AsyncClient
from app.services.rule_engine import rule_engine

def test_rule_engine_round_up():
    # 4.25 -> round up to 5.00 is 0.75
    assert float(rule_engine.calculate_round_up(4.25)) == 0.75
    # 10.00 -> whole number round up is 0.00
    assert float(rule_engine.calculate_round_up(10.00)) == 0.00
    # 0.01 -> round up to 1.00 is 0.99
    assert float(rule_engine.calculate_round_up(0.01)) == 0.99

def test_rule_engine_budget_status():
    status_info = rule_engine.compute_budget_status(200.0, 150.0)
    assert float(status_info["remaining"]) == 50.0
    assert status_info["percentage_used"] == 75.0
    assert status_info["is_over_budget"] is False

    over_budget = rule_engine.compute_budget_status(100.0, 120.0)
    assert float(over_budget["remaining"]) == -20.0
    assert over_budget["percentage_used"] == 120.0
    assert over_budget["is_over_budget"] is True

@pytest.mark.asyncio
async def test_wellness_health_score(client: AsyncClient, auth_headers: dict):
    res = await client.get("/api/wellness/score", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert "stress_score" in data
    assert "level" in data

@pytest.mark.asyncio
async def test_coach_chat(client: AsyncClient, auth_headers: dict):
    res = await client.post(
        "/api/coach/chat",
        headers=auth_headers,
        json={"message": "How can I start saving as a college student?"},
    )
    assert res.status_code == 200
    data = res.json()
    assert "ai_response" in data
    assert len(data["ai_response"]) > 0

@pytest.mark.asyncio
async def test_educator_overview(client: AsyncClient):
    res = await client.get("/api/educator/overview")
    assert res.status_code == 200
    data = res.json()
    assert "total_students_count" in data
    assert "total_aggregate_savings" in data
