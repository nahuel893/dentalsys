import uuid

from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    """Schema for user login."""

    email: EmailStr
    password: str
    clinic_id: uuid.UUID


class TokenResponse(BaseModel):
    """Schema for JWT token pair response."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    """Schema for token refresh request."""

    refresh_token: str
