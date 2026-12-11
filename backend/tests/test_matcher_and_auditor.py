from __future__ import annotations

from schemas.jd import JDAnalysis
from schemas.resume import ContactInfo, ExperienceItem, ResumeSchema, SkillCategory
from schemas.tailor import DiffCard
from services.matcher import canonicalize_skill, compute_keyword_coverage
from services.tailor import (
    apply_diff_cards_to_resume,
    audit_rewritten_bullet,
    estimate_layout_budget,
    parse_skills_text,
    skills_to_text,
)


def test_canonical_skill_synonyms_and_tech_boundaries() -> None:
    assert canonicalize_skill("k8s") == "kubernetes"
    assert canonicalize_skill("React.js") == "react"
    assert canonicalize_skill("PostgreSQL") == "postgresql"
    assert canonicalize_skill("C++") == "c++"

    resume = ResumeSchema(
        contact=ContactInfo(full_name="Test Engineer"),
        skills=[SkillCategory(category="Core", items=["Py", "K8s", "Postgres", "C++", "NextJS"])],
        experience=[
            ExperienceItem(
                id="exp1",
                company="Corp",
                role="SWE",
                bullets=["Maintained RESTful APIs and Amazon Web Services ECS tasks."],
            )
        ],
    )
    jd = JDAnalysis(
        role_title="Senior Engineer",
        company_name="Acme",
        must_have_skills=["Python", "Kubernetes", "PostgreSQL", "C++", "AWS", "Terraform"],
        nice_to_have_skills=["Next.js", "GraphQL"],
    )

    score, details, matched, missing, m_must, miss_must, m_nice, miss_nice = compute_keyword_coverage(resume, jd)
    assert "Python" in m_must
    assert "Kubernetes" in m_must
    assert "PostgreSQL" in m_must
    assert "C++" in m_must
    assert "AWS" in m_must
    assert "Terraform" in miss_must
    assert "Next.js" in m_nice
    assert "GraphQL" in miss_nice
    assert 60.0 <= score <= 85.0
    assert len(details) == 8


def test_programmatic_hallucination_auditor_detects_invented_tools_and_metrics() -> None:
    source_text = (
        "Senior Backend Engineer at CloudCorp. Skills: Python, FastAPI, PostgreSQL, Docker.\n"
        "Built REST APIs in Python and FastAPI that reduced response time by 35%."
    )
    jd = JDAnalysis(
        role_title="Staff Platform Engineer",
        company_name="TargetCo",
        must_have_skills=["Python", "FastAPI", "Kubernetes", "Kafka", "Terraform"],
        nice_to_have_skills=["Go"],
    )

    # Clean grounded rewrite -> verified
    status_ok, flagged_ok, _ = audit_rewritten_bullet(
        original_bullet="Built REST APIs in Python and FastAPI that reduced response time by 35%.",
        rewritten_text="Engineered high-throughput Python and FastAPI REST APIs, cutting response time by 35%.",
        full_source_text=source_text,
        jd_analysis=jd,
    )
    assert status_ok == "verified"
    assert flagged_ok == []

    # Hallucinated Kubernetes + invented 60% metric -> warning with exact flagged_terms
    status_bad, flagged_bad, reason_bad = audit_rewritten_bullet(
        original_bullet="Built REST APIs in Python and FastAPI that reduced response time by 35%.",
        rewritten_text="Orchestrated Python, FastAPI, and Kubernetes workloads on Kafka, improving throughput by 60%.",
        full_source_text=source_text,
        jd_analysis=jd,
    )
    assert status_bad == "warning"
    flagged_lower = [f.lower() for f in flagged_bad]
    assert "kubernetes" in flagged_lower
    assert "kafka" in flagged_lower
    assert any("60%" in f for f in flagged_lower)
    assert "Warning" in reason_bad


def test_layout_budget_detects_one_page_overflow() -> None:
    compact = ResumeSchema(
        contact=ContactInfo(full_name="Compact"),
        summary="Short summary.",
        experience=[ExperienceItem(id="e1", company="A", role="SWE", bullets=["Did X", "Did Y"])],
    )
    budget_ok = estimate_layout_budget(compact)
    assert budget_ok.fits_one_page is True

    bloated = ResumeSchema(
        contact=ContactInfo(full_name="Bloated"),
        summary=" ".join(["Detailed sentence about distributed backend systems."] * 20),
        experience=[
            ExperienceItem(
                id=f"e{i}",
                company=f"Company {i}",
                role="Engineer",
                bullets=["Engineered large-scale distributed pipelines and services across multiple regions and clouds." * 2] * 5,
            )
            for i in range(6)
        ],
    )
    budget_over = estimate_layout_budget(bloated)
    assert budget_over.fits_one_page is False
    assert budget_over.estimated_pages > 1.0


def test_skills_diff_card_updates_resume_score_and_budget() -> None:
    base = ResumeSchema(
        contact=ContactInfo(full_name="Skill Tester"),
        skills=[SkillCategory(category="Languages", items=["Python"])],
        experience=[ExperienceItem(id="e1", company="A", role="SWE", bullets=["Built Python services."])],
    )
    jd = JDAnalysis(
        role_title="AI Engineer",
        company_name="Acme",
        must_have_skills=["Python", "TypeScript", "REST APIs", "LLM APIs"],
        nice_to_have_skills=["JSON"],
    )

    before_kw, *_ = compute_keyword_coverage(base, jd)
    orig_txt = skills_to_text(base.skills)
    updated_txt = f"{orig_txt}, TypeScript\nFrameworks & APIs: REST APIs\nAI & LLM Tools: LLM APIs\nTools & Practices: JSON"

    card = DiffCard(
        id="skills:skills:0",
        section="skills",
        item_id="skills",
        bullet_index=0,
        parent_title="Technical Skills (JD Skill Additions)",
        original_text=orig_txt,
        tailored_text=updated_txt,
        status="accepted",
    )

    updated = apply_diff_cards_to_resume(base, [card])
    assert [c.category for c in updated.skills] == [
        "Languages",
        "Frameworks & APIs",
        "AI & LLM Tools",
        "Tools & Practices",
    ]
    assert "TypeScript" in updated.skills[0].items

    after_kw, _, matched, missing, *_ = compute_keyword_coverage(updated, jd)
    assert after_kw == 100.0
    assert after_kw > before_kw
    assert missing == []
    assert "TypeScript" in matched

    # Reverting (rejected) restores original skills
    reverted = apply_diff_cards_to_resume(base, [card.model_copy(update={"status": "rejected"})])
    assert reverted.skills == base.skills

    budget_before = estimate_layout_budget(base)
    budget_after = estimate_layout_budget(updated)
    assert budget_after.estimated_lines > budget_before.estimated_lines
    assert parse_skills_text("Languages: Python, TypeScript | Tools: JSON")[1].items == ["JSON"]
