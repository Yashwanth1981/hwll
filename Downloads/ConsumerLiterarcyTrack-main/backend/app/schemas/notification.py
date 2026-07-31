from datetime import datetime
from pydantic import BaseModel, ConfigDict


class NotificationResponse(BaseModel):
    id: int
    user_id: int
    type: str
    title: str
    body: str
    read_at: datetime | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
