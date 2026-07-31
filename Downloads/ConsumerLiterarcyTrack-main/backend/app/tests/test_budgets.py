import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_create_and_get_budget(client: AsyncClient, auth_headers: dict):
    # Create budget
    res = await client.post(
        "/api/budgets",
        headers=auth_headers,
        json={
            "category": "Dining",
            "monthly_limit": 250.00,
            "month": "2026-07",
        },
    )
    assert res.status_code == 201
    b_data = res.json()
    assert b_data["category"] == "Dining"
    assert float(b_data["monthly_limit"]) == 250.00

    # List budgets
    list_res = await client.get("/api/budgets?month=2026-07", headers=auth_headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

@pytest.mark.asyncio
async def test_duplicate_budget_rejection(client: AsyncClient, auth_headers: dict):
    payload = {
        "category": "Groceries",
        "monthly_limit": 300.00,
        "month": "2026-07",
    }
    res1 = await client.post("/api/budgets", headers=auth_headers, json=payload)
    assert res1.status_code == 201

    res2 = await client.post("/api/budgets", headers=auth_headers, json=payload)
    assert res2.status_code == 400

@pytest.mark.asyncio
async def test_budget_status(client: AsyncClient, auth_headers: dict):
    # Create budget
    await client.post(
        "/api/budgets",
        headers=auth_headers,
        json={
            "category": "Coffee",
            "monthly_limit": 50.00,
            "month": "2026-07",
        },
    )

    res = await client.get("/api/budgets/status?month=2026-07", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert "categories" in data
    assert "total_budget" in data
