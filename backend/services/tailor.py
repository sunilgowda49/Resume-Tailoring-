from __future__ import annotations

import copy
import math
import re
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel, Field

from core.config import EmbeddingProviderName, Settings
from core.logging import get_logger
from core.text_utils import sanitize_ascii_text, sanitize_resume_ascii
from schemas.jd import JDAnalysis
from schemas.resume import ExperienceItem, ProjectItem, ResumeSchema, SkillCategory
from schemas.tailor import (
    ATSScoreBreakdown,
    DiffCard,
    LayoutBudget,
    RescoreResponse,
    TailorResponse,
)
from services.llm_provider import LLMProvider
from services.matcher import (
    CANONICAL_SKILL_SYNONYMS,
    canonicalize_skill,
    expand_skill_variants,
    extract_jd_analysis,
    resume_to_text,
    score_resume_against_jd,
    score_text_chunks_against_query,
    text_contains_term,
)

logger = get_logger(__name__)

ProgressCallback = Callable[[dict[str, Any]], Awaitable[None]]

REWRITE_SYSTEM_PROMPT = """You are an elite, ethical Executive Resume Writer and ATS Optimization Specialist.
You rewrite a candidate's professional summary and selected experience/project bullets to maximize alignment with the Target Job Description.

STRICT ANTI-HALLUCINATION RULES (MANDATORY):
1. ZERO FABRICATION: NEVER invent metrics, percentages, dollar figures, user counts, team sizes, latencies, tools, frameworks, programming languages, cloud services, certifications, or job titles not explicitly present in the candidate's original resume.
2. PRESERVE TRUTH: Every technical tool, technology, domain concept, and quantitative number in a rewritten bullet MUST be grounded in the candidate's original resume.
3. STRONG ACTION VERBS & CLARITY: Start bullets with strong, accurate action verbs (e.g., Architected, Engineered, Built, Optimized, Automated, Reduced, Led, Delivered) and structure with Impact/Method/Outcome where supported by the original facts.
4. NATURAL KEYWORD ALIGNMENT: Where the candidate genuinely performed the work using equivalent phrasing, align terminology naturally to the JD's terminology (without stuffing or fabricating).
5. ONE-PAGE CONCISENESS & ASCII PUNCTUATION: Keep each bullet crisp, impact-focused, and concise (1-2 lines, ~12-22 words) and summary tight (2 sentences, max ~45 words). NEVER delete technical skills. Use standard ASCII punctuation ONLY (-, ', ", ,, ., :) - never use em-dashes, en-dashes, non-breaking hyphens, or special Unicode symbols.
6. RETURN EVERY CARD ID: You must return a rewrite entry for every `card_id` provided in the input list.
"""


class RewrittenBulletItem(BaseModel):
    card_id: str
    tailored_text: str


class RewriteBatchOutput(BaseModel):
    tailored_summary: str
    rewritten_bullets: list[RewrittenBulletItem] = Field(default_factory=list)


# Common English / resume acronyms that are NOT hallucinated tech tools
_BENIGN_ACRONYMS: set[str] = {
    "US", "USA", "UK", "EU", "UN", "IT", "HR", "QA", "UI", "UX", "PM",
    "B2B", "B2C", "SAAS", "KPI", "KPIS", "OKR", "OKRS", "ROI", "SLA", "SLAS",
    "API", "APIS", "SDK", "CLI", "GUI", "URL", "HTTP", "HTTPS", "JSON", "XML",
    "CSV", "PDF", "HTML", "CSS", "CEO", "CTO", "VP", "SR", "JR", "BA", "BS",
    "MS", "MBA", "PHD", "GPA", "AM", "PM", "EST", "PST", "UTC", "FY", "Q1",
    "Q2", "Q3", "Q4", "R&D", "SSO", "RBAC", "CRUD", "MVC", "OOP", "SOLID",
    "DRY", "TDD", "BDD", "CPU", "GPU", "RAM", "IO", "OS", "VM", "DNS", "SSL",
    "TLS", "SSH", "TCP", "UDP", "IP", "ID", "IDS", "UUID", "JWT", "CORS",
}

_STOPWORDS_LOWER: set[str] = {
    "the", "and", "for", "with", "that", "this", "from", "into", "over", "under",
    "using", "used", "use", "via", "across", "within", "through", "between",
    "while", "where", "which", "when", "than", "then", "also", "more", "most",
    "high", "low", "new", "large", "small", "fast", "real", "time", "end",
    "data", "code", "work", "team", "teams", "user", "users", "system", "systems",
    "service", "services", "application", "applications", "app", "apps", "platform",
    "product", "products", "feature", "features", "process", "processes", "pipeline",
    "pipelines", "model", "models", "project", "projects", "solution", "solutions",
    "performance", "reliability", "scalability", "security", "quality", "design",
    "architecture", "engineering", "development", "deployment", "testing", "monitoring",
    "built", "build", "building", "created", "create", "developed", "develop",
    "designed", "designing", "implemented", "implement", "engineered", "architected",
    "optimized", "optimize", "improved", "improve", "reduced", "reduce", "increased",
    "increase", "automated", "automate", "delivered", "deliver", "led", "managed",
    "collaborated", "worked", "supported", "maintained", "deployed", "integrated",
    "streamlined", "accelerated", "enhanced", "established", "migrated", "refactored",
    "tested", "validated", "analyzed", "configured", "orchestrated", "spearheaded",
    "owned", "drove", "scaled", "launched", "enabled", "ensured", "resolved",
    "senior", "junior", "lead", "staff", "principal", "engineer", "developer",
    "software", "backend", "frontend", "fullstack", "full-stack", "cloud", "web",
    "production", "staging", "enterprise", "internal", "external", "customer",
    "customers", "client", "clients", "business", "technical", "modern", "clean",
    "robust", "scalable", "reliable", "efficient", "automated", "key", "core",
    "multiple", "various", "several", "including", "such", "based", "driven",
}


def estimate_layout_budget(
    resume: ResumeSchema,
    *,
    selected_exp_ids: list[str] | None = None,
    selected_proj_ids: list[str] | None = None,
    dropped_count: int = 0,
    max_lines: int = 52,
) -> LayoutBudget:
    """Estimate line consumption on a US Letter 1-page ATS layout (10pt body, 0.45in margins)."""
    lines = 3  # Contact header + divider
    if resume.summary.strip():
        lines += 2 + max(1, math.ceil(len(resume.summary.strip()) / 95))

    non_empty_skills = [s for s in resume.skills if s.items]
    if non_empty_skills:
        lines += 1  # Section heading
        for cat in non_empty_skills:
            skill_str = f"{cat.category}: {', '.join(cat.items)}"
            lines += max(1, math.ceil(len(skill_str) / 98))

    if resume.experience:
        lines += 1
        for exp in resume.experience:
            lines += 2  # Company/Role/Dates header
            for bullet in exp.bullets:
                lines += max(1, math.ceil(len(bullet.strip()) / 92))

    if resume.projects:
        lines += 1
        for proj in resume.projects:
            lines += 1  # Project title + stack line
            for bullet in proj.bullets:
                lines += max(1, math.ceil(len(bullet.strip()) / 92))

    if resume.education:
        lines += 1 + len(resume.education) * 2

    if resume.certifications:
        lines += 1 + len(resume.certifications)

    estimated_pages = round(max(0.2, lines / float(max_lines)), 2)
    return LayoutBudget(
        estimated_lines=lines,
        max_one_page_lines=max_lines,
        estimated_pages=estimated_pages,
        fits_one_page=lines <= max_lines,
        selected_experience_ids=selected_exp_ids if selected_exp_ids is not None else [e.id for e in resume.experience],
        selected_project_ids=selected_proj_ids if selected_proj_ids is not None else [p.id for p in resume.projects],
        dropped_items_count=dropped_count,
    )


async def smart_select_one_page_profile(
    resume: ResumeSchema,
    jd_analysis: JDAnalysis,
    job_description: str,
    *,
    embedding_provider: EmbeddingProviderName | None = None,
    gemini_api_key_override: str | None = None,
    settings: Settings | None = None,
) -> tuple[ResumeSchema, LayoutBudget, dict[str, float]]:
    """
    Rank experiences, projects, and bullets against the JD and select the highest-value
    subset that fits cleanly on 1 page while preserving career continuity.
    """
    selected = copy.deepcopy(resume)
    jd_query = "\n".join(
        [
            jd_analysis.role_title,
            " ".join(jd_analysis.must_have_skills),
            " ".join(jd_analysis.key_responsibilities),
            job_description[:1500],
        ]
    )

    jd_terms = jd_analysis.must_have_skills + jd_analysis.nice_to_have_skills + jd_analysis.domain_keywords

    def _keyword_density(text: str) -> float:
        lower = text.lower()
        if not jd_terms:
            return 0.0
        hits = sum(
            1 for term in jd_terms
            if any(text_contains_term(lower, var) for var in expand_skill_variants(term))
        )
        return min(1.0, hits / max(3.0, len(jd_terms) * 0.45))

    # Gather all bullets for batch semantic scoring
    bullet_texts: list[str] = []
    bullet_keys: list[tuple[str, str, int]] = []

    for exp in selected.experience:
        for b_idx, b in enumerate(exp.bullets):
            bullet_texts.append(f"{exp.role} at {exp.company}: {b}")
            bullet_keys.append(("experience", exp.id, b_idx))

    for proj in selected.projects:
        for b_idx, b in enumerate(proj.bullets):
            bullet_texts.append(f"{proj.name} ({', '.join(proj.tech_stack)}): {b}")
            bullet_keys.append(("project", proj.id, b_idx))

    sem_scores = await score_text_chunks_against_query(
        bullet_texts,
        jd_query,
        embedding_provider=embedding_provider,
        gemini_api_key_override=gemini_api_key_override,
        settings=settings,
    )

    relevance_map: dict[str, float] = {}
    exp_bullet_scores: dict[str, list[tuple[int, float]]] = {e.id: [] for e in selected.experience}
    proj_bullet_scores: dict[str, list[tuple[int, float]]] = {p.id: [] for p in selected.projects}

    for (kind, item_id, b_idx), raw_txt, sem in zip(bullet_keys, bullet_texts, sem_scores):
        kw = _keyword_density(raw_txt)
        combined = round(0.65 * sem + 0.35 * kw, 4)
        card_key = f"{kind}:{item_id}:{b_idx}"
        relevance_map[card_key] = combined
        if kind == "experience":
            exp_bullet_scores[item_id].append((b_idx, combined))
        else:
            proj_bullet_scores[item_id].append((b_idx, combined))

    # Compute fixed overhead lines (header, summary, skills, education, certifications)
    fixed_lines = 4  # Contact + margins
    if selected.summary.strip():
        fixed_lines += 2 + min(3, max(1, math.ceil(len(selected.summary.strip()) / 95)))
    non_empty_skills = [s for s in selected.skills if s.items]
    if non_empty_skills:
        fixed_lines += 1 + sum(max(1, math.ceil(len(f"{s.category}: {', '.join(s.items)}") / 98)) for s in non_empty_skills)
    if selected.education:
        fixed_lines += 1 + len(selected.education) * 2
    if selected.certifications:
        fixed_lines += 1 + min(3, len(selected.certifications))

    max_one_page_lines = 52
    available_lines = max(14, max_one_page_lines - fixed_lines)

    # Rank experiences: preserve most recent role first, then combine relevance & recency
    exp_ranked: list[tuple[int, ExperienceItem, float]] = []
    total_exps = max(1, len(selected.experience))
    for idx, exp in enumerate(selected.experience):
        scores = [sc for _, sc in exp_bullet_scores.get(exp.id, [])]
        avg_rel = sum(scores) / len(scores) if scores else 0.25
        recency_bonus = (total_exps - idx) / total_exps * 0.25
        exp_ranked.append((idx, exp, avg_rel + recency_bonus))

    # Rank projects purely by JD relevance + keyword density
    proj_ranked: list[tuple[int, ProjectItem, float]] = []
    for idx, proj in enumerate(selected.projects):
        scores = [sc for _, sc in proj_bullet_scores.get(proj.id, [])]
        avg_rel = sum(scores) / len(scores) if scores else _keyword_density(f"{proj.name} {' '.join(proj.tech_stack)}")
        proj_ranked.append((idx, proj, avg_rel))

    # Select bullets per experience (prioritizing top relevant bullets while keeping chronological order)
    def _trim_bullets(bullets: list[str], scores: list[tuple[int, float]], cap: int) -> list[str]:
        if len(bullets) <= cap:
            return bullets
        top_indices = {idx for idx, _ in sorted(scores, key=lambda x: x[1], reverse=True)[:cap]}
        return [b for i, b in enumerate(bullets) if i in top_indices]

    used_lines = 0
    kept_exps: list[tuple[int, ExperienceItem]] = []
    kept_projs: list[tuple[int, ProjectItem]] = []
    dropped_count = 0

    # Allocate ~70% of dynamic budget to experience (if projects exist), else 100%
    exp_budget = int(available_lines * (0.72 if selected.projects else 1.0))

    # Always keep experiences sorted chronologically in final output, select by priority score
    for orig_idx, exp, _prio in sorted(exp_ranked, key=lambda x: (0 if x[0] == 0 else 1, -x[2])):
        max_b = 4 if orig_idx == 0 else 3
        trimmed = _trim_bullets(exp.bullets, exp_bullet_scores.get(exp.id, []), max_b)
        item_lines = 2 + sum(max(1, math.ceil(len(b) / 92)) for b in trimmed)
        if used_lines + item_lines <= exp_budget or len(kept_exps) == 0:
            exp_copy = exp.model_copy(deep=True)
            exp_copy.bullets = trimmed
            kept_exps.append((orig_idx, exp_copy))
            used_lines += item_lines
            dropped_count += max(0, len(exp.bullets) - len(trimmed))
        else:
            dropped_count += 1

    # Restore original chronological order for experiences
    kept_exps.sort(key=lambda x: x[0])
    selected.experience = [item for _, item in kept_exps]

    # Allocate remaining budget to top projects
    for orig_idx, proj, _prio in sorted(proj_ranked, key=lambda x: -x[2]):
        trimmed = _trim_bullets(proj.bullets, proj_bullet_scores.get(proj.id, []), 3)
        item_lines = 1 + sum(max(1, math.ceil(len(b) / 92)) for b in trimmed)
        if used_lines + item_lines <= available_lines:
            proj_copy = proj.model_copy(deep=True)
            proj_copy.bullets = trimmed
            kept_projs.append((orig_idx, proj_copy))
            used_lines += item_lines
            dropped_count += max(0, len(proj.bullets) - len(trimmed))
        else:
            dropped_count += 1

    kept_projs.sort(key=lambda x: x[0])
    selected.projects = [item for _, item in kept_projs]

    # Recompute relevance map keyed to final selected indices
    final_rel: dict[str, float] = {}
    for exp in selected.experience:
        orig_exp = next((e for e in resume.experience if e.id == exp.id), None)
        for new_idx, b in enumerate(exp.bullets):
            orig_idx = orig_exp.bullets.index(b) if orig_exp and b in orig_exp.bullets else new_idx
            final_rel[f"experience:{exp.id}:{new_idx}"] = relevance_map.get(f"experience:{exp.id}:{orig_idx}", 0.5)
    for proj in selected.projects:
        orig_proj = next((p for p in resume.projects if p.id == proj.id), None)
        for new_idx, b in enumerate(proj.bullets):
            orig_idx = orig_proj.bullets.index(b) if orig_proj and b in orig_proj.bullets else new_idx
            final_rel[f"project:{proj.id}:{new_idx}"] = relevance_map.get(f"project:{proj.id}:{orig_idx}", 0.5)

    budget = estimate_layout_budget(
        selected,
        selected_exp_ids=[e.id for e in selected.experience],
        selected_proj_ids=[p.id for p in selected.projects],
        dropped_count=dropped_count,
        max_lines=max_one_page_lines,
    )
    return selected, budget, final_rel


def _normalize_number_token(token: str) -> str:
    return re.sub(r"[,\s]+", "", token.strip().lower())


def _extract_numeric_tokens(text: str) -> set[str]:
    """Extract metrics, percentages, dollar figures, multipliers, and standalone quantities."""
    matches = re.findall(r"(?:\$|€|£)?\d+(?:[.,]\d+)?(?:\s?(?:%|k|m|b|x|\+|ms|s|hrs?|years?|yrs?))?", text, flags=re.IGNORECASE)
    return {_normalize_number_token(m) for m in matches if m.strip() and any(ch.isdigit() for ch in m)}


def _extract_technical_entities(text: str, jd_analysis: JDAnalysis) -> list[str]:
    """
    Extract technical skills, tools, acronyms, and JD keywords from a rewritten bullet
    so the programmatic auditor can cross-check them against the original resume.
    """
    found: list[str] = []
    seen_canon: set[str] = set()
    lower = text.lower()

    # 1. Check all canonical skills and JD skills/keywords
    candidate_terms: list[str] = list(CANONICAL_SKILL_SYNONYMS.keys())
    for aliases in CANONICAL_SKILL_SYNONYMS.values():
        candidate_terms.extend(aliases)
    candidate_terms.extend(jd_analysis.must_have_skills)
    candidate_terms.extend(jd_analysis.nice_to_have_skills)
    candidate_terms.extend(jd_analysis.domain_keywords)

    for term in candidate_terms:
        clean = term.strip()
        if not clean or len(clean) < 2:
            continue
        if clean.lower() in _STOPWORDS_LOWER:
            continue
        if text_contains_term(lower, clean):
            canon = canonicalize_skill(clean)
            if canon not in seen_canon:
                seen_canon.add(canon)
                found.append(clean)

    # 2. Extract uppercase acronyms (e.g., AWS, GCP, CI/CD, gRPC, Kafka) & CamelCase/dot-tech tokens
    special_tokens = re.findall(
        r"\b(?:[A-Z]{2,}[A-Z0-9/+.#-]*|[A-Za-z]+\.[A-Za-z0-9]+|[A-Z][a-z]+[A-Z][A-Za-z0-9]*)\b",
        text,
    )
    for tok in special_tokens:
        if tok.upper() in _BENIGN_ACRONYMS:
            continue
        if tok.lower() in _STOPWORDS_LOWER:
            continue
        canon = canonicalize_skill(tok)
        if canon not in seen_canon:
            seen_canon.add(canon)
            found.append(tok)

    return found


def audit_rewritten_bullet(
    *,
    original_bullet: str,
    rewritten_text: str,
    full_source_text: str,
    jd_analysis: JDAnalysis,
    is_summary: bool = False,
) -> tuple[str, list[str], str]:
    """
    Programmatic Anti-Hallucination Auditor:
    Verifies every rewritten bullet/summary against the candidate's original source text.
    Returns (audit_status, flagged_terms, audit_reason).
    """
    flagged: list[str] = []
    seen_flagged: set[str] = set()

    def _add_flag(label: str) -> None:
        key = label.lower().strip()
        if key and key not in seen_flagged:
            seen_flagged.add(key)
            flagged.append(label)

    # 1. Metric & numeric consistency check:
    # Numbers in a specific bullet must exist in the original bullet (or full source for summary)
    metric_baseline = full_source_text if is_summary else f"{original_bullet}\n{full_source_text}"
    orig_nums = _extract_numeric_tokens(original_bullet if not is_summary else full_source_text)
    full_nums = _extract_numeric_tokens(metric_baseline)
    new_nums = _extract_numeric_tokens(rewritten_text)

    for num in sorted(new_nums):
        # Allow a metric if it appears in the same bullet, or if it's a small natural word-like year/version in full source
        if num not in orig_nums and num not in full_nums:
            _add_flag(num)
        elif not is_summary and num not in orig_nums:
            # Flag metrics transplanted from a totally different job/section
            _add_flag(f"{num} (not in original bullet)")

    # 2. Technical skill, tool, and entity grounding check against the full original resume
    source_lower = full_source_text.lower()
    entities = _extract_technical_entities(rewritten_text, jd_analysis)

    for entity in entities:
        variants = expand_skill_variants(entity)
        # Also allow sub-words if multi-word domain phrase words all appear? No — strict check for exact/synonym match!
        grounded = any(text_contains_term(source_lower, var) for var in variants)
        if not grounded:
            # Allow multi-word JD domain phrases like "system architecture" if the constituent non-stopword nouns exist in source
            words = [w for w in re.split(r"[\s/,-]+", entity.lower()) if w and w not in _STOPWORDS_LOWER]
            if len(words) >= 2 and all(text_contains_term(source_lower, w) for w in words):
                grounded = True
        if not grounded:
            _add_flag(entity)

    if flagged:
        return (
            "warning",
            flagged,
            f"Warning • Check ungrounded terms not found in source: {', '.join(flagged)}",
        )
    return (
        "verified",
        [],
        "Verified • Grounded in source resume",
    )


def _find_matched_jd_keywords(text: str, jd_analysis: JDAnalysis) -> list[str]:
    lower = text.lower()
    matched: list[str] = []
    seen: set[str] = set()
    for term in jd_analysis.must_have_skills + jd_analysis.nice_to_have_skills + jd_analysis.domain_keywords:
        clean = term.strip()
        canon = canonicalize_skill(clean)
        if not clean or canon in seen:
            continue
        if any(text_contains_term(lower, var) for var in expand_skill_variants(clean)):
            seen.add(canon)
            matched.append(clean)
    return matched[:8]


def skills_to_text(skills: list[SkillCategory]) -> str:
    """Format categorized skills into clean newline-delimited Category: item1, item2 text."""
    lines: list[str] = []
    for cat in skills:
        cleaned_items = [item.strip() for item in cat.items if item and item.strip()]
        if cleaned_items:
            name = (cat.category or "Technical Skills").strip()
            lines.append(f"{name}: {', '.join(cleaned_items)}")
    return "\n".join(lines)


def parse_skills_text(text: str) -> list[SkillCategory]:
    """Parse newline- or pipe-delimited `Category: item1, item2` skill lines into SkillCategory objects."""
    if not text or not text.strip():
        return []
    raw_lines = [line.strip() for line in re.split(r"[\r\n]+", text) if line.strip()]
    # Support single-line pipe-separated fallback as well
    if len(raw_lines) == 1 and "|" in raw_lines[0]:
        raw_lines = [seg.strip() for seg in raw_lines[0].split("|") if seg.strip()]

    categories: list[SkillCategory] = []
    by_name: dict[str, SkillCategory] = {}

    for line in raw_lines:
        if ":" in line:
            cat_name, items_raw = line.split(":", 1)
            cat_label = cat_name.strip() or "Technical Skills"
        else:
            cat_label = "Technical Skills"
            items_raw = line

        items = [part.strip() for part in items_raw.split(",") if part.strip()]
        if not items:
            continue

        key = cat_label.lower()
        if key not in by_name:
            obj = SkillCategory(category=cat_label, items=[])
            by_name[key] = obj
            categories.append(obj)

        seen_items = {existing.lower() for existing in by_name[key].items}
        for item in items:
            if item.lower() not in seen_items:
                seen_items.add(item.lower())
                by_name[key].items.append(item)

    return categories


def apply_diff_cards_to_resume(
    base_resume: ResumeSchema,
    diff_cards: list[DiffCard],
    *,
    treat_pending_as_tailored: bool = False,
) -> ResumeSchema:
    """
    Produce a concrete ResumeSchema reflecting accepted/edited (or optionally pending) diff cards.
    Rejected or pending cards retain original_text unless `treat_pending_as_tailored=True`.
    """
    updated = copy.deepcopy(base_resume)
    exp_map = {exp.id: exp for exp in updated.experience}
    proj_map = {proj.id: proj for proj in updated.projects}

    for card in diff_cards:
        use_tailored = card.status == "accepted" or (treat_pending_as_tailored and card.status == "pending")
        chosen_text = (
            (card.edited_text if card.edited_text is not None and card.edited_text.strip() else card.tailored_text)
            if use_tailored
            else card.original_text
        )

        if card.section == "summary":
            updated.summary = chosen_text
        elif card.section == "skills":
            updated.skills = parse_skills_text(chosen_text)
        elif card.section == "experience":
            exp = exp_map.get(card.item_id)
            if exp and 0 <= card.bullet_index < len(exp.bullets):
                exp.bullets[card.bullet_index] = chosen_text
        elif card.section == "project":
            proj = proj_map.get(card.item_id)
            if proj and 0 <= card.bullet_index < len(proj.bullets):
                proj.bullets[card.bullet_index] = chosen_text

    return updated


async def run_tailoring_pipeline(
    *,
    resume: ResumeSchema,
    raw_resume_text: str,
    job_description: str,
    llm_provider: LLMProvider,
    company_override: str | None = None,
    role_override: str | None = None,
    embedding_provider: EmbeddingProviderName | None = None,
    gemini_api_key_override: str | None = None,
    settings: Settings | None = None,
    on_progress: ProgressCallback | None = None,
) -> TailorResponse:
    """
    Execute the 6-stage anti-hallucination AI resume tailoring pipeline:
      1. JD Extractor
      2. Baseline ATS Scoring
      3. Smart 1-Page Profile Selector
      4. LLM Bullet & Summary Rewriter
      5. Programmatic Hallucination Auditor
      6. Post-Tailoring ATS Re-Scoring
    """
    pipeline_steps: list[dict[str, Any]] = []

    async def _emit(step_id: str, title: str, status: str, detail: str = "") -> None:
        entry = {"id": step_id, "title": title, "status": status, "detail": detail}
        pipeline_steps.append(entry)
        if on_progress:
            await on_progress(entry)

    full_source_text = f"{raw_resume_text}\n\n{resume_to_text(resume)}".strip()

    # Step 1: JD Extractor
    await _emit("jd_extract", "Extracting JD requirements & skills", "in_progress")
    jd_analysis = await extract_jd_analysis(
        job_description,
        llm_provider,
        company_override=company_override,
        role_override=role_override,
    )
    await _emit(
        "jd_extract",
        "Extracting JD requirements & skills",
        "done",
        f"{jd_analysis.role_title} at {jd_analysis.company_name} ({len(jd_analysis.must_have_skills)} must-have skills)",
    )

    # Step 2: Baseline ATS Score
    await _emit("baseline_score", "Computing baseline ATS match score", "in_progress")
    before_score = await score_resume_against_jd(
        resume,
        jd_analysis,
        job_description,
        embedding_provider=embedding_provider,
        gemini_api_key_override=gemini_api_key_override,
        settings=settings,
    )
    await _emit(
        "baseline_score",
        "Computing baseline ATS match score",
        "done",
        f"Baseline ATS Score: {before_score.overall_score}%",
    )

    # Step 3: Smart 1-Page Selector
    await _emit("smart_select", "Selecting highest-impact 1-page content", "in_progress")
    selected_resume, layout_budget, relevance_map = await smart_select_one_page_profile(
        resume,
        jd_analysis,
        job_description,
        embedding_provider=embedding_provider,
        gemini_api_key_override=gemini_api_key_override,
        settings=settings,
    )
    await _emit(
        "smart_select",
        "Selecting highest-impact 1-page content",
        "done",
        f"Selected {len(selected_resume.experience)} roles, {len(selected_resume.projects)} projects ({layout_budget.estimated_lines} est. lines)",
    )

    # Step 4: Prepare cards & run Bullet Rewriter
    await _emit("rewrite", "Tailoring summary & bullets to JD", "in_progress")
    draft_cards: list[dict[str, Any]] = []
    for exp in selected_resume.experience:
        date_span = " - ".join(filter(None, [exp.start_date, exp.end_date]))
        parent_title = f"{exp.role} - {exp.company}" if exp.company else exp.role
        for b_idx, bullet in enumerate(exp.bullets):
            cid = f"exp:{exp.id}:{b_idx}"
            draft_cards.append(
                {
                    "card_id": cid,
                    "section": "experience",
                    "item_id": exp.id,
                    "bullet_index": b_idx,
                    "parent_title": parent_title or "Experience",
                    "parent_subtitle": date_span,
                    "original_text": bullet,
                    "relevance_score": relevance_map.get(f"experience:{exp.id}:{b_idx}", 0.5),
                }
            )

    for proj in selected_resume.projects:
        parent_title = proj.name or "Project"
        subtitle = ", ".join(proj.tech_stack) if proj.tech_stack else proj.role_or_tech
        for b_idx, bullet in enumerate(proj.bullets):
            cid = f"proj:{proj.id}:{b_idx}"
            draft_cards.append(
                {
                    "card_id": cid,
                    "section": "project",
                    "item_id": proj.id,
                    "bullet_index": b_idx,
                    "parent_title": parent_title,
                    "parent_subtitle": subtitle,
                    "original_text": bullet,
                    "relevance_score": relevance_map.get(f"project:{proj.id}:{b_idx}", 0.5),
                }
            )

    bullet_input_lines = "\n".join(
        f"- card_id: {item['card_id']} | context: {item['parent_title']} | original: {item['original_text']}"
        for item in draft_cards
    )

    rewrite_user_prompt = (
        f"TARGET ROLE: {jd_analysis.role_title}\n"
        f"TARGET COMPANY: {jd_analysis.company_name}\n"
        f"MUST-HAVE SKILLS: {', '.join(jd_analysis.must_have_skills)}\n"
        f"NICE-TO-HAVE SKILLS: {', '.join(jd_analysis.nice_to_have_skills)}\n"
        f"KEY RESPONSIBILITIES: {' | '.join(jd_analysis.key_responsibilities[:8])}\n\n"
        f"CANDIDATE EXISTING SKILLS: {', '.join(item for cat in selected_resume.skills for item in cat.items)}\n"
        f"CANDIDATE ORIGINAL SUMMARY:\n{selected_resume.summary or '(No summary present — write a grounded 2-sentence summary using ONLY skills/experience present in the candidate resume.)'}\n\n"
        f"SELECTED BULLETS TO REWRITE:\n{bullet_input_lines}\n\n"
        "Rewrite `tailored_summary` and every bullet in `rewritten_bullets` with its exact `card_id`. "
        "Remember: ZERO fabricated tools, metrics, or facts."
    )

    rewrite_result = await llm_provider.generate_json(
        system_prompt=REWRITE_SYSTEM_PROMPT,
        user_prompt=rewrite_user_prompt,
        schema_model=RewriteBatchOutput,
        temperature=0.2,
    )
    rewritten_lookup = {
        item.card_id: sanitize_ascii_text(item.tailored_text)
        for item in rewrite_result.rewritten_bullets
        if sanitize_ascii_text(item.tailored_text)
    }

    await _emit(
        "rewrite",
        "Tailoring summary & bullets to JD",
        "done",
        f"Rewrote summary + {len(draft_cards)} bullets using {llm_provider.provider_name}",
    )

    # Step 5: Programmatic Hallucination Auditor
    await _emit("audit", "Running programmatic hallucination audit", "in_progress")
    diff_cards: list[DiffCard] = []

    # Summary diff card
    summary_original = sanitize_ascii_text(selected_resume.summary)
    summary_tailored = sanitize_ascii_text(rewrite_result.tailored_summary or summary_original)
    if summary_tailored:
        sum_status, sum_flagged, sum_reason = audit_rewritten_bullet(
            original_bullet=summary_original or full_source_text,
            rewritten_text=summary_tailored,
            full_source_text=full_source_text,
            jd_analysis=jd_analysis,
            is_summary=True,
        )
        diff_cards.append(
            DiffCard(
                id="summary:summary:0",
                section="summary",
                item_id="summary",
                bullet_index=0,
                parent_title="Professional Summary",
                parent_subtitle=jd_analysis.role_title,
                original_text=summary_original,
                tailored_text=summary_tailored,
                status="pending",
                audit_status="warning" if sum_status == "warning" else "verified",
                flagged_terms=sum_flagged,
                audit_reason=sum_reason,
                relevance_score=1.0,
                matched_jd_keywords=_find_matched_jd_keywords(summary_tailored, jd_analysis),
            )
        )

    for item in draft_cards:
        tailored_txt = rewritten_lookup.get(item["card_id"], item["original_text"]).strip()
        audit_status, flagged_terms, audit_reason = audit_rewritten_bullet(
            original_bullet=item["original_text"],
            rewritten_text=tailored_txt,
            full_source_text=full_source_text,
            jd_analysis=jd_analysis,
            is_summary=False,
        )
        diff_cards.append(
            DiffCard(
                id=item["card_id"],
                section=item["section"],
                item_id=item["item_id"],
                bullet_index=item["bullet_index"],
                parent_title=item["parent_title"],
                parent_subtitle=item["parent_subtitle"],
                original_text=item["original_text"],
                tailored_text=tailored_txt,
                status="pending",
                audit_status="warning" if audit_status == "warning" else "verified",
                flagged_terms=flagged_terms,
                audit_reason=audit_reason,
                relevance_score=item["relevance_score"],
                matched_jd_keywords=_find_matched_jd_keywords(tailored_txt, jd_analysis),
            )
        )

    warning_count = sum(1 for c in diff_cards if c.audit_status == "warning")
    await _emit(
        "audit",
        "Running programmatic hallucination audit",
        "done",
        f"{len(diff_cards) - warning_count}/{len(diff_cards)} verified grounded ({warning_count} warnings)",
    )

    # Step 6: Build tailored_resume and compute real after_score
    await _emit("rescore", "Re-scoring tailored ATS alignment", "in_progress")
    tailored_resume = apply_diff_cards_to_resume(
        selected_resume,
        diff_cards,
        treat_pending_as_tailored=True,
    )
    after_score = await score_resume_against_jd(
        tailored_resume,
        jd_analysis,
        job_description,
        embedding_provider=embedding_provider,
        gemini_api_key_override=gemini_api_key_override,
        settings=settings,
    )
    layout_budget = estimate_layout_budget(
        tailored_resume,
        selected_exp_ids=[e.id for e in tailored_resume.experience],
        selected_proj_ids=[p.id for p in tailored_resume.projects],
        dropped_count=layout_budget.dropped_items_count,
    )
    await _emit(
        "rescore",
        "Re-scoring tailored ATS alignment",
        "done",
        f"Score delta: {before_score.overall_score}% → {after_score.overall_score}%",
    )

    return TailorResponse(
        jd_analysis=jd_analysis,
        before_score=before_score,
        after_score=after_score,
        selected_resume=sanitize_resume_ascii(selected_resume),
        tailored_resume=sanitize_resume_ascii(tailored_resume),
        diff_cards=diff_cards,
        layout_budget=layout_budget,
        llm_provider=llm_provider.provider_name,
        llm_model=llm_provider.model,
        embedding_provider=after_score.embedding_provider,
        pipeline_steps=pipeline_steps,
    )


async def rescore_live_edits(
    *,
    original_resume: ResumeSchema,
    raw_resume_text: str,
    jd_analysis: JDAnalysis,
    job_description: str,
    selected_resume: ResumeSchema,
    diff_cards: list[DiffCard],
    embedding_provider: EmbeddingProviderName | None = None,
    gemini_api_key_override: str | None = None,
    settings: Settings | None = None,
) -> RescoreResponse:
    """
    Re-audit any inline edits, assemble the active resume from accepted/rejected cards,
    recalculate the exact hybrid ATS score, and recompute the 1-page layout budget.
    """
    full_source_text = f"{raw_resume_text}\n\n{resume_to_text(original_resume)}".strip()
    updated_cards: list[DiffCard] = []

    for card in diff_cards:
        c = card.model_copy(deep=True)
        active_text = (
            c.edited_text.strip()
            if c.edited_text is not None and c.edited_text.strip()
            else c.tailored_text
        )
        if c.status == "rejected":
            active_text = c.original_text

        if c.section == "skills":
            active_cats = parse_skills_text(active_text)
            source_lower = full_source_text.lower()
            ungrounded_skills = [
                item
                for cat in active_cats
                for item in cat.items
                if not any(text_contains_term(source_lower, var) for var in expand_skill_variants(item))
            ]
            if ungrounded_skills:
                c.audit_status = "warning"
                c.flagged_terms = ungrounded_skills
                c.audit_reason = (
                    "User-added JD skills (verify you possess these before exporting): "
                    + ", ".join(ungrounded_skills)
                )
            else:
                c.audit_status = "verified"
                c.flagged_terms = []
                c.audit_reason = "Verified • Grounded in source resume"
        else:
            audit_status, flagged_terms, audit_reason = audit_rewritten_bullet(
                original_bullet=c.original_text or full_source_text,
                rewritten_text=active_text,
                full_source_text=full_source_text,
                jd_analysis=jd_analysis,
                is_summary=(c.section == "summary"),
            )
            c.audit_status = "warning" if audit_status == "warning" else "verified"
            c.flagged_terms = flagged_terms
            c.audit_reason = audit_reason
        c.matched_jd_keywords = _find_matched_jd_keywords(active_text, jd_analysis)
        updated_cards.append(c)

    current_resume = sanitize_resume_ascii(
        apply_diff_cards_to_resume(
            selected_resume,
            updated_cards,
            treat_pending_as_tailored=False,
        )
    )
    current_score = await score_resume_against_jd(
        current_resume,
        jd_analysis,
        job_description,
        embedding_provider=embedding_provider,
        gemini_api_key_override=gemini_api_key_override,
        settings=settings,
    )
    layout_budget = estimate_layout_budget(
        current_resume,
        selected_exp_ids=[e.id for e in current_resume.experience],
        selected_proj_ids=[p.id for p in current_resume.projects],
    )
    return RescoreResponse(
        current_resume=current_resume,
        current_score=current_score,
        diff_cards=updated_cards,
        layout_budget=layout_budget,
    )
