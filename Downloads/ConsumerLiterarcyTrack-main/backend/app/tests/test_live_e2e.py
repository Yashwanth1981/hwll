import asyncio
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.main import app
from app.core.database import Base, get_db

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
)

TestAsyncSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

async def run_live_e2e_suite():
    # 1. Initialize schema in SQLite test DB
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async def _override_get_db():
        async with TestAsyncSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
        print("--- [1] Health Check ---")
        health = await client.get("/health")
        print("Health response:", health.status_code, health.json())
        assert health.status_code == 200

        print("\n--- [2] User Registration ---")
        reg_payload = {
            "email": "student_e2e@university.edu",
            "password": "Password123!",
            "full_name": "Jordan Lee",
            "university": "Tech Institute",
        }
        reg_res = await client.post("/api/auth/register", json=reg_payload)
        print("Register response:", reg_res.status_code, reg_res.json())
        assert reg_res.status_code == 201
        token = reg_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        print("\n--- [3] CSV Bank Statement Upload & Round-Up Calculation ---")
        csv_data = (
            "Date,Amount,Category,Merchant,Type,Description\n"
            "2026-07-01,3.40,Dining,Starbucks,debit,Morning coffee\n"
            "2026-07-02,15.75,Groceries,Campus Store,debit,Snacks\n"
            "2026-07-03,250.00,Income,Campus Job,credit,Paycheck\n"
        )
        files = {"file": ("bank_statement.csv", csv_data.encode("utf-8"), "text/csv")}
        upload_res = await client.post("/api/transactions/upload", headers=headers, files=files)
        print("Upload response:", upload_res.status_code, upload_res.json())
        assert upload_res.status_code == 201
        assert upload_res.json()["imported_count"] == 3
        # 3.40 -> 0.60, 15.75 -> 0.25 => Total 0.85
        assert float(upload_res.json()["total_round_up_amount"]) == 0.85

        print("\n--- [4] Financial Goal Creation ---")
        goal_res = await client.post(
            "/api/goals",
            headers=headers,
            json={"title": "New Laptop", "target_amount": 1200.00, "category": "Electronics"},
        )
        print("Goal response:", goal_res.status_code, goal_res.json())
        assert goal_res.status_code == 201

        print("\n--- [5] Monthly Budget Setup & Status ---")
        budget_res = await client.post(
            "/api/budgets",
            headers=headers,
            json={"category": "Dining", "monthly_limit": 150.00, "month": "2026-07"},
        )
        print("Budget response:", budget_res.status_code, budget_res.json())
        assert budget_res.status_code == 201

        status_res = await client.get("/api/budgets/status?month=2026-07", headers=headers)
        print("Budget status response:", status_res.status_code, status_res.json())
        assert status_res.status_code == 200

        print("\n--- [6] Wellness Stress Score ---")
        wellness_res = await client.get("/api/wellness/score", headers=headers)
        print("Wellness score response:", wellness_res.status_code, wellness_res.json())
        assert wellness_res.status_code == 200

        print("\n--- [7] AI Coach Chat ---")
        coach_res = await client.post(
            "/api/coach/chat",
            headers=headers,
            json={"message": "How can I optimize my food budget while keeping up savings?"},
        )
        print("Coach response:", coach_res.status_code, coach_res.json())
        assert coach_res.status_code == 200

        print("\n--- [8] Educator Dashboard Analytics ---")
        edu_res = await client.get("/api/educator/overview")
        print("Educator overview response:", edu_res.status_code, edu_res.json())
        assert edu_res.status_code == 200

    app.dependency_overrides.clear()
    print("\n==========================================")
    print("ALL LIVE END-TO-END TESTS PASSED SUCCESSFULLY!")
    print("==========================================")

if __name__ == "__main__":
    asyncio.run(run_live_e2e_suite())
