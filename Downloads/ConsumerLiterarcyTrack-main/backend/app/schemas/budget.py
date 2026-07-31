from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class BudgetCreate(BaseModel):
    category: str
    monthly_limit: Decimal
    month: str  # YYYY-MM


class BudgetUpdate(BaseModel):
    monthly_limit: Decimal | None = None


class BudgetResponse(BaseModel):
    id: int
    user_id: int
    category: str
    monthly_limit: Decimal
    month: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BudgetCategoryStatus(BaseModel):
    category: str
    monthly_limit: Decimal
    current_spend: Decimal
    remaining: Decimal
    percentage_used: float
    is_over_budget: bool


class BudgetStatusResponse(BaseModel):
    month: str
    total_budget: Decimal
    total_spent: Decimal
    categories: list[BudgetCategoryStatus]
