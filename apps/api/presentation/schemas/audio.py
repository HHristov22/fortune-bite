from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class Processing(BaseModel):
    scheduled: bool


class Voice(BaseModel):
    id: str
    label: str
    sample_url: str | None


class Item(BaseModel):
    fortune_id: UUID
    status: str
    error_code: str | None
    preview_url: str | None


class Preparation(BaseModel):
    version: int
    status: str
    total: int
    ready: int
    failed: int
    items: list[Item]


class Retry(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RetryResult(BaseModel):
    status: Literal["queued"]
