from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from schemas.jd import JDAnalysis
from schemas.resume import ResumeSchema
from schemas.tailor import ATSScoreBreakdown, DiffCard


class TailoredVersionCreate(BaseModel):
    master_profile_id: str | None = None
    company_name: str = Field(min_length=1, max_length=255)
    role_title: str = Field(min_length=1, max_length=255)
    job_description: str = Field(min_length=10)
    jd_analysis: JDAnalysis
    before_score: ATSScoreBreakdown
    after_score: ATSScoreBreakdown
    tailored_resume: ResumeSchema
    diff_cards: list[DiffCard]
    llm_provider: str
    llm_model: str
    embedding_provider: str = "local"


class TailoredVersionOut(BaseModel):
    id: str
    user_id: str
    master_profile_id: str | None
    company_name: str
    role_title: str
    job_description: str
    jd_analysis: JDAnalysis
    before_score: float
    after_score: float
    before_score_breakdown: ATSScoreBreakdown
    after_score_breakdown: ATSScoreBreakdown
    tailored_resume: ResumeSchema
    diff_cards: list[DiffCard]
    llm_provider: str
    llm_model: str
    embedding_provider: str
    created_at: datetime
    updated_at: datetime


class TailoredVersionSummary(BaseModel):
    id: str
    company_name: str
    role_title: str
    before_score: float
    after_score: float
    llm_provider: str
    llm_model: str
    created_at: datetime
    updated_at: datetime
