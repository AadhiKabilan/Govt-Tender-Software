"""
Pydantic schemas for User API.
"""
from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserBase(BaseModel):
    username: str = Field(..., min_length=1, max_length=128)
    email: EmailStr = Field(..., max_length=256)
    full_name: Optional[str] = Field(None, max_length=256)
    phone: Optional[str] = Field(None, max_length=64)
    role: str = Field(default="staff", pattern="^(admin|manager|staff)$")
    is_active: bool = True


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, max_length=128)


class UserUpdate(BaseModel):
    username: Optional[str] = Field(None, min_length=1, max_length=128)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, max_length=256)
    phone: Optional[str] = Field(None, max_length=64)
    role: Optional[str] = Field(None, pattern="^(admin|manager|staff)$")
    is_active: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=6, max_length=128)


from datetime import datetime

class UserResponse(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: Optional[datetime] = None


class PaginatedUsers(BaseModel):
    items: list[UserResponse]
    total: int
    page: int
    page_size: int
    total_pages: int