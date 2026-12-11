from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from schemas.jd import JDAnalysis
from schemas.resume import ResumeSchema

AuditStatus = Literal["verified", "warning"]
DiffCardStatus = Literal["pending", "accepted", "rejected"]
DiffSection = Literal["summary", "experience", "project", "skills"]
EmbeddingProviderName = Literal["local", "gemini"]


class SkillMatchItem(BaseModel):
    skill: str
    canonical: str
    category: Literal["must_have", "nice_to_have"]
    matched: bool
    matched_in: list[str] = Field(default_factory=list)


class ATSScoreBreakdown(BaseModel):
    overall_score: float = Field(ge=0.0, le=100.0)
    keyword_score: float = Field(ge=0.0, le=100.0)
    semantic_score: float = Field(ge=0.0, le=100.0)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    matched_must_have: list[str] = Field(default_factory=list)
    missing_must_have: list[str] = Field(default_factory=list)
    matched_nice_to_have: list[str] = Field(default_factory=list)
    missing_nice_to_have: list[str] = Field(default_factory=list)
    skill_details: list[SkillMatchItem] = Field(default_factory=list)
    keyword_coverage_count: int = 0
    total_jd_skills: int = 0
    embedding_provider: str = "local"


class DiffCard(BaseModel):
    id: str
    section: DiffSection
    item_id: str
    bullet_index: int
    parent_title: str
    parent_subtitle: str = ""
    original_text: str
    tailored_text: str
    edited_text: str | None = None
    status: DiffCardStatus = "pending"
    audit_status: AuditStatus = "verified"
    flagged_terms: list[str] = Field(default_factory=list)
    audit_reason: str = ""
    relevance_score: float = 0.0
    matched_jd_keywords: list[str] = Field(default_factory=list)


class LayoutBudget(BaseModel):
    estimated_lines: int
    max_one_page_lines: int = 52
    estimated_pages: float
    fits_one_page: bool
    selected_experience_ids: list[str] = Field(default_factory=list)
    selected_project_ids: list[str] = Field(default_factory=list)
    dropped_items_count: int = 0


class TailorRequest(BaseModel):
    resume: ResumeSchema
    raw_resume_text: str = Field(min_length=20)
    job_description: str = Field(min_length=30)
    company_name: str | None = None
    role_title: str | None = None
    master_profile_id: str | None = None
    embedding_provider: EmbeddingProviderName | None = None


class TailorResponse(BaseModel):
    jd_analysis: JDAnalysis
    before_score: ATSScoreBreakdown
    after_score: ATSScoreBreakdown
    selected_resume: ResumeSchema
    tailored_resume: ResumeSchema
    diff_cards: list[DiffCard]
    layout_budget: LayoutBudget
    llm_provider: str
    llm_model: str
    embedding_provider: str
    pipeline_steps: list[dict[str, Any]] = Field(default_factory=list)


class RescoreRequest(BaseModel):
    original_resume: ResumeSchema
    raw_resume_text: str
    jd_analysis: JDAnalysis
    job_description: str
    selected_resume: ResumeSchema
    diff_cards: list[DiffCard]
    embedding_provider: EmbeddingProviderName | None = None


class RescoreResponse(BaseModel):
    current_resume: ResumeSchema
    current_score: ATSScoreBreakdown
    diff_cards: list[DiffCard]
    layout_budget: LayoutBudget
