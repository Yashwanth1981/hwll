from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class SavingManualCreate(BaseModel):
    amount: Decimal
    goal_id: int | None = None


class SavingResponse(BaseModel):
    id: int
    user_id: int
    goal_id: int | None = None
    amount: Decimal
    source: str
    triggered_by_transaction_id: int | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SavingListResponse(BaseModel):
    items: list[SavingResponse]
    total_amount: Decimal
    count: int
