from __future__ import annotations

import io
from pathlib import Path

import pytest

from schemas.resume import (
    CertificationItem,
    ContactInfo,
    EducationItem,
    ExperienceItem,
    ProjectItem,
    ResumeSchema,
    SkillCategory,
)
from services.exporter import export_docx, export_pdf, render_ats_html, render_typst_source
from services.parser import extract_docx_text, extract_pdf_text, extract_raw_text


def _build_fixture_resume() -> ResumeSchema:
    return ResumeSchema(
        contact=ContactInfo(
            full_name="Jordan Alvarez",
            email="jordan.alvarez@example.com",
            phone="+1 (555) 234-8910",
            location="Austin, TX",
            linkedin="linkedin.com/in/jordanalvarez",
            github="github.com/jalvarez",
        ),
        summary="Backend software engineer with 5 years of experience building Python and FastAPI microservices on AWS.",
        skills=[
            SkillCategory(category="Languages & Frameworks", items=["Python", "FastAPI", "TypeScript", "React"]),
            SkillCategory(category="Data & Cloud", items=["PostgreSQL", "Redis", "Docker", "AWS"]),
        ],
        experience=[
            ExperienceItem(
                id="exp_1",
                company="Northstar Cloud",
                role="Senior Backend Engineer",
                location="Austin, TX",
                start_date="2022",
                end_date="Present",
                bullets=[
                    "Architected FastAPI microservices handling 12,000 requests/min with 99.95% uptime on AWS ECS.",
                    "Reduced PostgreSQL p95 query latency by 42% using composite indexing and Redis read-through caching.",
                ],
            )
        ],
        projects=[
            ProjectItem(
                id="proj_1",
                name="OpenMetrics Gateway",
                tech_stack=["Python", "FastAPI", "Docker"],
                start_date="2023",
                end_date="2023",
                bullets=["Built an open-source telemetry proxy streaming structured metrics into PostgreSQL."],
            )
        ],
        education=[
            EducationItem(
                id="edu_1",
                institution="University of Texas at Austin",
                degree="B.S.",
                field_of_study="Computer Science",
                graduation_date="2019",
                gpa="3.82",
            )
        ],
        certifications=[
            CertificationItem(
                id="cert_1",
                name="AWS Certified Developer - Associate",
                issuer="Amazon Web Services",
                date="2023",
            )
        ],
    )


def test_export_and_reextract_pdf_and_docx() -> None:
    resume = _build_fixture_resume()

    # 1. Generate real PDF and verify selectable text via PyMuPDF / pdfplumber extractor
    pdf_bytes, engine = export_pdf(resume, engine="auto")
    assert len(pdf_bytes) > 1500
    assert engine in {"typst", "weasyprint", "reportlab"}

    extracted_pdf, page_count, pdf_eng, _warnings = extract_pdf_text(pdf_bytes)
    assert page_count == 1
    assert "Jordan Alvarez" in extracted_pdf
    assert "FastAPI" in extracted_pdf
    assert "42%" in extracted_pdf
    assert pdf_eng in {"pymupdf", "pdfplumber", "pymupdf+pdfplumber"}

    # 2. Generate real DOCX and verify extraction via python-docx extractor
    docx_bytes = export_docx(resume)
    assert len(docx_bytes) > 5000
    extracted_docx, _pages, docx_eng, _ = extract_docx_text(docx_bytes)
    assert docx_eng == "python-docx"
    assert "Jordan Alvarez" in extracted_docx
    assert "Northstar Cloud" in extracted_docx
    assert "OpenMetrics Gateway" in extracted_docx


def test_typst_and_html_templates_escape_special_characters() -> None:
    resume = _build_fixture_resume()
    resume.experience[0].bullets.append("Saved $1.2M annually using C++ & C# optimizations at 99.9% SLA <prod>.")

    typ_src = render_typst_source(resume)
    assert "\\$1.2M" in typ_src
    assert "\\<prod\\>" in typ_src

    html_src = render_ats_html(resume)
    assert "&lt;prod&gt;" in html_src
    assert "C++ &amp; C#" in html_src


def test_unsupported_extension_raises_parse_error() -> None:
    from core.exceptions import ResumeParseError

    with pytest.raises(ResumeParseError):
        extract_raw_text("resume.txt", b"plain text")


def test_ascii_sanitization_and_dense_one_page_autofit() -> None:
    from core.text_utils import sanitize_ascii_text

    dirty = "Built full\u2011stack \u201creal\u2014time\u201d \ufb01lters \u2192 2023\u20132026 \u25a0"
    cleaned = sanitize_ascii_text(dirty)
    assert cleaned == 'Built full-stack "real-time" filters -> 2023-2026 -'
    assert all(ord(ch) < 128 for ch in cleaned)

    dense = _build_fixture_resume()
    dense.summary = (
        "Detail-oriented Computer Science engineer with full\u2011stack \u2014 AI/LLM \u2013 web skills. "
        "Experienced building production React, Python, and FastAPI systems."
    )
    dense.skills.extend(
        [
            SkillCategory(category="AI & LLM Tools", items=["LLM APIs", "Prompt design", "AI tools", "Agent tool-calling frameworks"]),
            SkillCategory(category="Tools & Practices", items=["JSON", "REST APIs", "Git", "GitHub", "Jira", "Adapter pattern"]),
        ]
    )
    dense.experience.append(
        ExperienceItem(
            id="exp_2",
            company="Second Corp",
            role="Web Developer Intern",
            start_date="Jan 2021",
            end_date="Dec 2021",
            bullets=[
                "Built responsive HTML, CSS, JavaScript, and React components for customer workflows.",
                "Collaborated across sprint teams using Git and Jira to ship three production releases.",
                "Documented REST API contracts and automated JSON schema checks.",
            ],
        )
    )
    dense.projects.append(
        ProjectItem(
            id="proj_2",
            name="Skin Disease Detection Pipeline",
            tech_stack=["Python", "OpenCV", "CNN", "LSTM"],
            bullets=[
                "Built deep-learning classification pipeline with OpenCV preprocessing and CNN/LSTM layers.",
                "Evaluated precision and recall across validation cohorts to improve screening reliability.",
            ],
        )
    )
    dense.education.extend(
        [
            EducationItem(id="edu_2", institution="Polytechnic College", degree="Diploma", field_of_study="CSE", graduation_date="2021 – 2024", gpa="7.94"),
            EducationItem(id="edu_3", institution="High School", degree="10th Grade", field_of_study="State Board", graduation_date="2020 – 2021", gpa="75.0%"),
        ]
    )
    dense.certifications.extend(
        [
            CertificationItem(id="cert_2", name="Software Development — Certificate of Internship", issuer="Retail Pvt. Ltd.", date="2026"),
            CertificationItem(id="cert_3", name="Microsoft Certified: Azure AI Fundamentals", issuer="Microsoft", date="2025"),
            CertificationItem(id="cert_4", name="Python for Data Science", issuer="Coursera", date="2025"),
        ]
    )

    pdf_bytes, _ = export_pdf(dense, engine="auto")
    extracted_pdf, page_count, _, _ = extract_pdf_text(pdf_bytes)
    assert page_count == 1
    assert all(ord(ch) < 128 for ch in extracted_pdf)
    assert "full-stack" in extracted_pdf
    assert "Prompt design" in extracted_pdf
