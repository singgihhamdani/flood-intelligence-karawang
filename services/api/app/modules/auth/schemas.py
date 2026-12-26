"""Pydantic schemas for minimal session authentication."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=256)


class AuthUserOut(BaseModel):
    id: UUID
    email: str
    full_name: str
    is_active: bool
    roles: list[str]
    permissions: list[str]
    last_login_at: datetime | None = None


class LogoutOut(BaseModel):
    status: str = "logged_out"


class UserSummaryOut(BaseModel):
    id: UUID
    email: str
    full_name: str
    is_active: bool
    roles: list[str]
    last_login_at: datetime | None = None
    created_at: datetime


class UserCreateIn(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    full_name: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=8, max_length=256)
    roles: list[str] = Field(..., min_length=1, max_length=4)


class UserUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    is_active: bool | None = None
    roles: list[str] | None = Field(default=None, min_length=1, max_length=4)
    password: str | None = Field(default=None, min_length=8, max_length=256)
