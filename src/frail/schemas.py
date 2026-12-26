"""Validated API request models."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class TransactionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    sender_account: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")
    receiver_account: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")
    amount: float = Field(gt=0, le=100_000_000, allow_inf_nan=False)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    channel: str = Field(default="transfer", min_length=2, max_length=32)
    counterparty: str = Field(default="", max_length=120)
    metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict, max_length=20)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def distinct_accounts(self) -> "TransactionCreate":
        if self.sender_account.casefold() == self.receiver_account.casefold():
            raise ValueError("sender_account and receiver_account must be different")
        return self


class TransactionBulk(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transactions: list[TransactionCreate] = Field(min_length=1, max_length=500)


class CaseCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=4, max_length=160)
    transaction_ids: list[str] = Field(min_length=1, max_length=100)
    risk_score: int = Field(ge=0, le=100)
    notes: str = Field(default="", max_length=2000)


class CaseUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    status: Literal["open", "investigating", "closed"] | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_update_field(self) -> "CaseUpdate":
        if self.status is None and self.notes is None:
            raise ValueError("At least one of status or notes must be provided")
        return self



class LoginRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    password: str = Field(min_length=1, max_length=128)


class UserCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=12, max_length=128)
    role: Literal["admin", "investigator", "analyst", "viewer"]


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["admin", "investigator", "analyst", "viewer"] | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def require_update_field(self) -> "UserUpdate":
        if self.role is None and self.is_active is None:
            raise ValueError("At least one of role or is_active must be provided")
        return self


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)
