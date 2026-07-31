from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class GoalCreate(BaseModel):
    title: str
    target_amount: Decimal
    target_date: datetime | None = None
    category: str | None = None


class GoalUpdate(BaseModel):
    title: str | None = None
    target_amount: Decimal | None = None
    target_date: datetime | None = None
    category: str | None = None
    status: str | None = None  # active, completed, abandoned


class GoalResponse(BaseModel):
    id: int
    user_id: int
    title: str
    target_amount: Decimal
    current_amount: Decimal
    target_date: datetime | None = None
    category: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GoalForecastResponse(BaseModel):
    goal_id: int
    title: str
    target_amount: Decimal
    current_amount: Decimal
    remaining_amount: Decimal
    daily_savings_rate: Decimal
    projected_completion_date: str | None
    days_remaining: int | None
    ai_narrative: str
