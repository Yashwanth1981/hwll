from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class TransactionResponse(BaseModel):
    id: int
    user_id: int
    date: datetime
    amount: Decimal
    category: str
    merchant: str
    type: str
    description: str | None = None
    source: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TransactionListResponse(BaseModel):
    items: list[TransactionResponse]
    total: int
    page: int
    page_size: int


class CSVImportResult(BaseModel):
    imported_count: int
    failed_count: int
    round_ups_generated: int
    total_round_up_amount: Decimal
    errors: list[str] = []
