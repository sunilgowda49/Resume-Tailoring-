from __future__ import annotations

from pydantic import BaseModel, Field


class JDAnalysis(BaseModel):
    role_title: str = "Target Role"
    company_name: str = "Target Company"
    seniority_level: str = ""
    must_have_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    key_responsibilities: list[str] = Field(default_factory=list)
    domain_keywords: list[str] = Field(default_factory=list)
