"""
User API routes - CRUD for user management.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ....core.database import get_db
from ....common.models import User
from ..application.service import UserService
from ..domain.schemas import PaginatedUsers, UserCreate, UserResponse, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=PaginatedUsers)
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    keyword: Optional[str] = Query(None, description="Search by username, email, name"),
    db: Session = Depends(get_db),
) -> PaginatedUsers:
    """List all users with pagination and search."""
    service = UserService(db)
    return service.list_users(page=page, page_size=page_size, keyword=keyword)


@router.post("", response_model=UserResponse, status_code=201)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Create a new user."""
    service = UserService(db)

    # Check for duplicate username/email
    if service.get_user_by_username(payload.username):
        raise HTTPException(status_code=400, detail="Username already exists")
    if service.get_user_by_email(payload.email):
        raise HTTPException(status_code=400, detail="Email already exists")

    user = service.create_user(payload)
    return UserResponse.model_validate(user)


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Get user by ID."""
    service = UserService(db)
    user = service.get_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse.model_validate(user)


@router.put("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Update user."""
    service = UserService(db)

    # Check for duplicate if changing username/email
    if payload.username and service.get_user_by_username(payload.username):
        existing = service.get_user_by_username(payload.username)
        if existing and existing.id != user_id:
            raise HTTPException(status_code=400, detail="Username already exists")

    if payload.email and service.get_user_by_email(payload.email):
        existing = service.get_user_by_email(payload.email)
        if existing and existing.id != user_id:
            raise HTTPException(status_code=400, detail="Email already exists")

    user = service.update_user(user_id, payload)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse.model_validate(user)


@router.delete("/{user_id}")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete user."""
    service = UserService(db)
    success = service.delete_user(user_id)
    if not success:
        raise HTTPException(status_code=404, detail="User not found")
    return {"status": "ok"}