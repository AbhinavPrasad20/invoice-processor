from pydantic import BaseModel, EmailStr
from uuid import UUID
from datetime import datetime


class UserRole(str):
    VIEWER = "viewer"
    APPROVER = "approver"
    ADMIN = "admin"


class User(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    role: str
    language: str = "de"
    is_active: bool = True
    created_at: datetime


class TokenPayload(BaseModel):
    sub: str   # user id
    email: str
    role: str
    exp: int
