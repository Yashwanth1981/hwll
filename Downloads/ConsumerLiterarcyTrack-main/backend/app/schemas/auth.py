from datetime import datetime
from pydantic import BaseModel, EmailStr, ConfigDict


class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    university: str | None = None


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str


class GoogleLoginRequest(BaseModel):
    id_token: str
    university: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user_id: int
    email: str
    full_name: str


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    university: str | None = None
    oauth_provider: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
