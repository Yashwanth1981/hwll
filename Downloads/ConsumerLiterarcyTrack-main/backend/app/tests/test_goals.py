import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_create_and_list_goals(client: AsyncClient, auth_headers: dict):
    # Create goal
    create_res = await client.post(
        "/api/goals",
        headers=auth_headers,
        json={
            "title": "Emergency Fund",
            "target_amount": 500.00,
            "category": "Savings",
        },
    )
    assert create_res.status_code == 201
    goal_data = create_res.json()
    assert goal_data["title"] == "Emergency Fund"
    assert float(goal_data["target_amount"]) == 500.00
    assert float(goal_data["current_amount"]) == 0.00

    # List goals
    list_res = await client.get("/api/goals", headers=auth_headers)
    assert list_res.status_code == 200
    goals = list_res.json()
    assert len(goals) == 1
    assert goals[0]["id"] == goal_data["id"]

@pytest.mark.asyncio
async def test_get_and_update_goal(client: AsyncClient, auth_headers: dict):
    create_res = await client.post(
        "/api/goals",
        headers=auth_headers,
        json={
            "title": "Textbooks",
            "target_amount": 300.00,
            "category": "Education",
        },
    )
    goal_id = create_res.json()["id"]

    # Get goal
    get_res = await client.get(f"/api/goals/{goal_id}", headers=auth_headers)
    assert get_res.status_code == 200
    assert get_res.json()["title"] == "Textbooks"

    # Update goal
    update_res = await client.patch(
        f"/api/goals/{goal_id}",
        headers=auth_headers,
        json={"title": "Updated Textbooks", "target_amount": 350.00},
    )
    assert update_res.status_code == 200
    assert update_res.json()["title"] == "Updated Textbooks"
    assert float(update_res.json()["target_amount"]) == 350.00

@pytest.mark.asyncio
async def test_delete_goal(client: AsyncClient, auth_headers: dict):
    create_res = await client.post(
        "/api/goals",
        headers=auth_headers,
        json={"title": "Spring Break", "target_amount": 200.00},
    )
    goal_id = create_res.json()["id"]

    del_res = await client.delete(f"/api/goals/{goal_id}", headers=auth_headers)
    assert del_res.status_code == 200

    get_res = await client.get(f"/api/goals/{goal_id}", headers=auth_headers)
    assert get_res.status_code == 404
