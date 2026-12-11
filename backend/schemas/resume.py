from __future__ import annotations

from uuid import uuid4

from pydantic import BaseModel, Field


def _short_id() -> str:
    return uuid4().hex[:10]


class ContactInfo(BaseModel):
    full_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""
    other_links: list[str] = Field(default_factory=list)


class SkillCategory(BaseModel):
    category: str = "Technical Skills"
    items: list[str] = Field(default_factory=list)


class ExperienceItem(BaseModel):
    id: str = Field(default_factory=_short_id)
    company: str = ""
    role: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    bullets: list[str] = Field(default_factory=list)


class ProjectItem(BaseModel):
    id: str = Field(default_factory=_short_id)
    name: str = ""
    role_or_tech: str = ""
    tech_stack: list[str] = Field(default_factory=list)
    url: str = ""
    start_date: str = ""
    end_date: str = ""
    bullets: list[str] = Field(default_factory=list)


class EducationItem(BaseModel):
    id: str = Field(default_factory=_short_id)
    institution: str = ""
    degree: str = ""
    field_of_study: str = ""
    location: str = ""
    graduation_date: str = ""
    gpa: str = ""
    honors: list[str] = Field(default_factory=list)


class CertificationItem(BaseModel):
    id: str = Field(default_factory=_short_id)
    name: str = ""
    issuer: str = ""
    date: str = ""
    credential_id: str = ""


class ResumeSchema(BaseModel):
    contact: ContactInfo = Field(default_factory=ContactInfo)
    summary: str = ""
    skills: list[SkillCategory] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)


class ParsedResumeResponse(BaseModel):
    resume: ResumeSchema
    raw_text: str
    extraction_engine: str
    page_count: int
    warnings: list[str] = Field(default_factory=list)
    profile_id: str | None = None
