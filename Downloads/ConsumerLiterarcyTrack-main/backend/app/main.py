from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routers import (
    auth,
    budgets,
    coach,
    educator,
    goals,
    negotiator,
    notifications,
    savings,
    transactions,
    wellness,
)

app = FastAPI(
    title=settings.APP_NAME,
    description="SpareChange AI Backend API - Round-up Savings & Financial Coaching for College Students",
    version="1.0.0",
    debug=settings.DEBUG,
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount all routers under /api prefix
app.include_router(auth.router, prefix="/api")
app.include_router(transactions.router, prefix="/api")
app.include_router(goals.router, prefix="/api")
app.include_router(savings.router, prefix="/api")
app.include_router(budgets.router, prefix="/api")
app.include_router(coach.router, prefix="/api")
app.include_router(negotiator.router, prefix="/api")
app.include_router(wellness.router, prefix="/api")
app.include_router(educator.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")


@app.get("/")
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME} API",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
    }