import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_register_user_success(client: AsyncClient):
    response = await client.post(
        "/api/auth/register",
        json={
            "email": "newuser@university.edu",
            "password": "SecurePassword123!",
            "full_name": "Jane Doe",
            "university": "State College",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert "access_token" in data
    assert data["email"] == "newuser@university.edu"
    assert data["full_name"] == "Jane Doe"

@pytest.mark.asyncio
async def test_register_duplicate_email(client: AsyncClient):
    payload = {
        "email": "duplicate@university.edu",
        "password": "SecurePassword123!",
        "full_name": "Jane Doe",
    }
    res1 = await client.post("/api/auth/register", json=payload)
    assert res1.status_code == 201

    res2 = await client.post("/api/auth/register", json=payload)
    assert res2.status_code == 400
    assert "already exists" in res2.json()["detail"]

@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    # Register first
    await client.post(
        "/api/auth/register",
        json={
            "email": "login_test@university.edu",
            "password": "MyPassword123!",
            "full_name": "Login Tester",
        },
    )

    # Login
    response = await client.post(
        "/api/auth/login",
        json={
            "email": "login_test@university.edu",
            "password": "MyPassword123!",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["email"] == "login_test@university.edu"

@pytest.mark.asyncio
async def test_login_invalid_password(client: AsyncClient):
    await client.post(
        "/api/auth/register",
        json={
            "email": "invalid_login@university.edu",
            "password": "CorrectPassword123!",
            "full_name": "Login Tester",
        },
    )

    response = await client.post(
        "/api/auth/login",
        json={
            "email": "invalid_login@university.edu",
            "password": "WrongPassword123!",
        },
    )
    assert response.status_code == 401

@pytest.mark.asyncio
async def test_get_current_user_me(client: AsyncClient, auth_headers: dict):
    response = await client.get("/api/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "student@university.edu"
    assert data["full_name"] == "Alex Student"
