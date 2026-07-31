from datetime import datetime
from pydantic import BaseModel, ConfigDict


class CoachChatRequest(BaseModel):
    message: str


class CoachChatResponse(BaseModel):
    user_message: str
    ai_response: str
    timestamp: datetime


class ChatMessageResponse(BaseModel):
    id: int
    user_id: int
    role: str
    message: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
