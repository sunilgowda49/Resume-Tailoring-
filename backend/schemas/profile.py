from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from schemas.resume import ResumeSchema


class MasterProfileCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    source_filename: str | None = None
    file_type: str | None = None
    raw_text: str = Field(min_length=1)
    parsed_json: ResumeSchema
    is_default: bool = True


class MasterProfileUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    parsed_json: ResumeSchema | None = None
    raw_text: str | None = None
    is_default: bool | None = None


class MasterProfileOut(BaseModel):
    id: str
    user_id: str
    title: str
    source_filename: str | None
    file_type: str | None
    raw_text: str
    parsed_json: ResumeSchema
    is_default: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
