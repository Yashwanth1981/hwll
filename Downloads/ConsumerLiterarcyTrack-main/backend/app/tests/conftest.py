import asyncio
import pytest
import pytest_asyncio
from typing import AsyncGenerator
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.main import app
from app.core.database import Base, get_db
from app.core.security import create_access_token, hash_password
from app.models.user import User

# In-memory SQLite for async testing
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

@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest_asyncio.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with TestAsyncSessionLocal() as session:
        yield session
        
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest_asyncio.fixture(scope="function")
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()

@pytest_asyncio.fixture(scope="function")
async def test_user(db_session: AsyncSession) -> User:
    user = User(
        email="student@university.edu",
        password_hash=hash_password("Password123!"),
        full_name="Alex Student",
        university="State University",
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user

from datetime import datetime, timedelta
from app.models.user_session import UserSession

@pytest_asyncio.fixture(scope="function")
async def auth_headers(test_user: User, db_session: AsyncSession) -> dict[str, str]:
    expires_delta = timedelta(minutes=60)
    token_str, jti, expires_at = create_access_token(
        data={"sub": str(test_user.id), "email": test_user.email},
        expires_delta=expires_delta,
    )
    session_record = UserSession(
        user_id=test_user.id,
        jwt_token_id=jti,
        device_info="test_runner",
        ip_address="127.0.0.1",
        expires_at=expires_at.replace(tzinfo=None),
    )
    db_session.add(session_record)
    await db_session.commit()
    return {"Authorization": f"Bearer {token_str}"}
