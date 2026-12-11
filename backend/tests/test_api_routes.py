from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from core.config import Settings, get_settings
from core.security import AuthUser, get_current_user
from database import Base, get_db
from main import app
from schemas.jd import JDAnalysis
from schemas.resume import ContactInfo, ExperienceItem, ResumeSchema, SkillCategory
from schemas.tailor import ATSScoreBreakdown, DiffCard


@pytest.fixture()
def client() -> TestClient:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def _override_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def _override_user() -> AuthUser:
        return AuthUser(id="test-user", email="test@example.com", mode="local")

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def test_health_and_settings_endpoints(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    settings_res = client.get("/api/settings/providers")
    assert settings_res.status_code == 200
    body = settings_res.json()
    provider_ids = {p["id"] for p in body["providers"]}
    assert provider_ids == {"gemini", "groq", "openrouter", "ollama"}


def test_profile_and_version_crud_lifecycle(client: TestClient) -> None:
    resume = ResumeSchema(
        contact=ContactInfo(full_name="Taylor Morgan", email="taylor@example.com"),
        summary="Full-stack engineer.",
        skills=[SkillCategory(category="Core", items=["Python", "TypeScript"])],
        experience=[
            ExperienceItem(
                id="exp1",
                company="Vanguard Systems",
                role="Software Engineer",
                bullets=["Developed FastAPI endpoints and React UI components."],
            )
        ],
    )

    create_profile = client.post(
        "/api/profiles",
        json={
            "title": "Taylor Morgan Master",
            "source_filename": "taylor.pdf",
            "file_type": "pdf",
            "raw_text": "Taylor Morgan Software Engineer Python TypeScript FastAPI React",
            "parsed_json": resume.model_dump(),
            "is_default": True,
        },
    )
    assert create_profile.status_code == 201
    profile_id = create_profile.json()["id"]

    default_profile = client.get("/api/profiles/default")
    assert default_profile.status_code == 200
    assert default_profile.json()["id"] == profile_id

    score_payload = ATSScoreBreakdown(
        overall_score=62.5,
        keyword_score=65.0,
        semantic_score=60.0,
        matched_skills=["Python", "TypeScript"],
        missing_skills=["Docker"],
        keyword_coverage_count=2,
        total_jd_skills=3,
    ).model_dump()

    after_payload = ATSScoreBreakdown(
        overall_score=88.0,
        keyword_score=90.0,
        semantic_score=86.0,
        matched_skills=["Python", "TypeScript"],
        missing_skills=["Docker"],
        keyword_coverage_count=2,
        total_jd_skills=3,
    ).model_dump()

    diff_card = DiffCard(
        id="exp:exp1:0",
        section="experience",
        item_id="exp1",
        bullet_index=0,
        parent_title="Software Engineer — Vanguard Systems",
        original_text="Developed FastAPI endpoints and React UI components.",
        tailored_text="Engineered FastAPI REST endpoints and TypeScript React UI components.",
        status="accepted",
        audit_status="verified",
        flagged_terms=[],
        audit_reason="Verified • Grounded in source resume",
    ).model_dump()

    create_version = client.post(
        "/api/versions",
        json={
            "master_profile_id": profile_id,
            "company_name": "Acme Robotics",
            "role_title": "Senior Full-Stack Engineer",
            "job_description": "Seeking engineer with Python, TypeScript, FastAPI, React, Docker.",
            "jd_analysis": JDAnalysis(
                role_title="Senior Full-Stack Engineer",
                company_name="Acme Robotics",
                must_have_skills=["Python", "TypeScript", "Docker"],
            ).model_dump(),
            "before_score": score_payload,
            "after_score": after_payload,
            "tailored_resume": resume.model_dump(),
            "diff_cards": [diff_card],
            "llm_provider": "gemini",
            "llm_model": "gemini-2.5-flash",
            "embedding_provider": "local",
        },
    )
    assert create_version.status_code == 201
    version_id = create_version.json()["id"]

    listed = client.get("/api/versions")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["company_name"] == "Acme Robotics"

    fetched = client.get(f"/api/versions/{version_id}")
    assert fetched.status_code == 200
    assert fetched.json()["after_score"] == 88.0

    # Export PDF and DOCX via API
    pdf_resp = client.post(
        "/api/exports",
        json={"resume": resume.model_dump(), "format": "pdf", "engine": "auto"},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert len(pdf_resp.content) > 1000

    docx_resp = client.post(
        "/api/exports",
        json={"resume": resume.model_dump(), "format": "docx"},
    )
    assert docx_resp.status_code == 200
    assert len(docx_resp.content) > 4000

    deleted = client.delete(f"/api/versions/{version_id}")
    assert deleted.status_code == 204


def test_supabase_jwt_verification_and_unauthenticated_401() -> None:
    import jwt
    from core.exceptions import UnauthorizedError
    from core.security import verify_supabase_token

    secret = "super-secret-supabase-jwt-test-key-32bytes"
    cfg = Settings(
        _env_file=None,
        supabase_url="https://example.supabase.co",
        supabase_jwt_secret=secret,
    )
    token = jwt.encode(
        {"sub": "user-uuid-123", "email": "sunil@example.com", "aud": "authenticated"},
        secret,
        algorithm="HS256",
    )
    user = verify_supabase_token(token, cfg)
    assert user.id == "user-uuid-123"
    assert user.email == "sunil@example.com"
    assert user.mode == "supabase"

    with pytest.raises(UnauthorizedError):
        verify_supabase_token("invalid.token.here", cfg)

    app.dependency_overrides[get_settings] = lambda: cfg
    try:
        with TestClient(app) as tc:
            res = tc.get("/api/profiles")
            assert res.status_code == 401
    finally:
        app.dependency_overrides.clear()
