from __future__ import annotations

import asyncio
import hashlib
import os
import re
from collections import OrderedDict
from typing import Iterable

import numpy as np

from core.config import EmbeddingProviderName, Settings, get_settings
from core.exceptions import ProviderConfigurationError, ProviderUpstreamError
from core.logging import get_logger
from schemas.jd import JDAnalysis
from schemas.resume import ResumeSchema
from schemas.tailor import ATSScoreBreakdown, SkillMatchItem
from services.llm_provider import LLMProvider

logger = get_logger(__name__)

JD_EXTRACT_SYSTEM_PROMPT = """You are an expert Technical Recruiter and ATS Job Description Analyzer.
Extract structured hiring requirements from the provided Job Description.

RULES:
1. Extract `must_have_skills`: concrete technical skills, tools, languages, frameworks, platforms, certifications, or core domain competencies explicitly required or strongly emphasized.
2. Extract `nice_to_have_skills`: preferred, bonus, or secondary skills mentioned in the JD.
3. Extract `role_title` and `company_name` accurately (if company name is not specified in the JD, use "Target Company").
4. Extract `key_responsibilities`: concise normalized statements of the core day-to-day responsibilities.
5. Extract `domain_keywords`: high-signal ATS phrases and methodologies from the JD (e.g., "distributed systems", "CI/CD", "microservices", "A/B testing").
6. Normalize skill names concisely (e.g., "Python", "React", "PostgreSQL", "AWS", "Kubernetes"). Avoid full sentences in skill lists.
"""

# Canonical skill -> known aliases/synonyms (all lowercase)
CANONICAL_SKILL_SYNONYMS: dict[str, set[str]] = {
    "python": {"python", "py", "python3"},
    "javascript": {"javascript", "js", "ecmascript", "es6"},
    "typescript": {"typescript", "ts"},
    "react": {"react", "react.js", "reactjs"},
    "next.js": {"next.js", "nextjs", "next"},
    "node.js": {"node.js", "nodejs", "node"},
    "express": {"express", "express.js", "expressjs"},
    "fastapi": {"fastapi"},
    "django": {"django"},
    "flask": {"flask"},
    "vue": {"vue", "vue.js", "vuejs"},
    "angular": {"angular", "angularjs"},
    "tailwind css": {"tailwind", "tailwindcss", "tailwind css"},
    "html/css": {"html", "css", "html5", "css3", "html/css"},
    "java": {"java"},
    "spring boot": {"spring boot", "springboot", "spring"},
    "c++": {"c++", "cpp"},
    "c#": {"c#", "csharp"},
    ".net": {".net", "dotnet", "asp.net"},
    "go": {"go", "golang"},
    "rust": {"rust"},
    "sql": {"sql", "structured query language"},
    "postgresql": {"postgresql", "postgres", "psql"},
    "mysql": {"mysql"},
    "sqlite": {"sqlite", "sqlite3"},
    "mongodb": {"mongodb", "mongo"},
    "redis": {"redis"},
    "elasticsearch": {"elasticsearch", "elastic"},
    "graphql": {"graphql"},
    "rest api": {"rest", "rest api", "rest apis", "restful", "restful apis", "restful api"},
    "docker": {"docker", "containers", "containerization"},
    "kubernetes": {"kubernetes", "k8s"},
    "aws": {"aws", "amazon web services"},
    "gcp": {"gcp", "google cloud", "google cloud platform"},
    "azure": {"azure", "microsoft azure"},
    "terraform": {"terraform", "iac", "infrastructure as code"},
    "ci/cd": {"ci/cd", "cicd", "continuous integration", "continuous deployment", "github actions", "gitlab ci", "jenkins"},
    "git": {"git", "github", "gitlab"},
    "linux": {"linux", "unix", "bash", "shell scripting"},
    "kafka": {"kafka", "apache kafka"},
    "spark": {"spark", "apache spark", "pyspark"},
    "airflow": {"airflow", "apache airflow"},
    "snowflake": {"snowflake"},
    "dbt": {"dbt"},
    "machine learning": {"machine learning", "ml"},
    "deep learning": {"deep learning", "dl"},
    "nlp": {"nlp", "natural language processing"},
    "llm": {"llm", "llms", "large language models", "large language model"},
    "generative ai": {"generative ai", "genai", "gen ai"},
    "rag": {"rag", "retrieval augmented generation", "retrieval-augmented generation"},
    "pytorch": {"pytorch", "torch"},
    "tensorflow": {"tensorflow", "tf"},
    "scikit-learn": {"scikit-learn", "sklearn"},
    "pandas": {"pandas"},
    "numpy": {"numpy"},
    "langchain": {"langchain"},
    "hugging face": {"huggingface", "hugging face", "transformers"},
    "microservices": {"microservices", "microservice architecture"},
    "distributed systems": {"distributed systems", "distributed computing"},
    "system design": {"system design", "architecture design"},
    "unit testing": {"unit testing", "pytest", "jest", "vitest", "automated testing"},
    "agile": {"agile", "scrum", "kanban"},
    "figma": {"figma"},
    "supabase": {"supabase"},
    "vercel": {"vercel"},
    "pydantic": {"pydantic"},
    "sqlalchemy": {"sqlalchemy"},
}

# Build reverse lookup: alias -> canonical
_ALIAS_TO_CANONICAL: dict[str, str] = {}
for _canonical, _aliases in CANONICAL_SKILL_SYNONYMS.items():
    _ALIAS_TO_CANONICAL[_canonical] = _canonical
    for _alias in _aliases:
        _ALIAS_TO_CANONICAL[_alias] = _canonical


def canonicalize_skill(skill: str) -> str:
    cleaned = re.sub(r"\s+", " ", skill.strip().lower())
    # Strip trailing parenthetical qualifiers like "AWS (EC2, S3)"
    base = re.sub(r"\s*\([^)]*\)$", "", cleaned).strip()
    if cleaned in _ALIAS_TO_CANONICAL:
        return _ALIAS_TO_CANONICAL[cleaned]
    if base in _ALIAS_TO_CANONICAL:
        return _ALIAS_TO_CANONICAL[base]
    return base or cleaned


def expand_skill_variants(skill: str) -> set[str]:
    cleaned = re.sub(r"\s+", " ", skill.strip().lower())
    base = re.sub(r"\s*\([^)]*\)$", "", cleaned).strip()
    canonical = canonicalize_skill(skill)
    variants: set[str] = {cleaned, base, canonical}
    if canonical in CANONICAL_SKILL_SYNONYMS:
        variants |= CANONICAL_SKILL_SYNONYMS[canonical]
    return {v for v in variants if v}


def text_contains_term(haystack_lower: str, term: str) -> bool:
    """Boundary-aware tech term matcher supporting tokens like C++, C#, .NET, Node.js."""
    if not term:
        return False
    escaped = re.escape(term.strip().lower())
    pattern = rf"(?<![a-z0-9_+#.]){escaped}(?![a-z0-9_+#.])"
    return re.search(pattern, haystack_lower) is not None


def _resume_sections_map(resume: ResumeSchema) -> dict[str, str]:
    skills_txt = " ".join(
        f"{cat.category}: {', '.join(cat.items)}" for cat in resume.skills if cat.items
    )
    exp_txt = "\n".join(
        f"{e.role} at {e.company}: " + " ".join(e.bullets) for e in resume.experience
    )
    proj_txt = "\n".join(
        f"{p.name} ({', '.join(p.tech_stack)} {p.role_or_tech}): " + " ".join(p.bullets)
        for p in resume.projects
    )
    edu_txt = "\n".join(
        f"{ed.degree} {ed.field_of_study} {ed.institution}" for ed in resume.education
    )
    cert_txt = "\n".join(f"{c.name} {c.issuer}" for c in resume.certifications)
    return {
        "summary": resume.summary or "",
        "skills": skills_txt,
        "experience": exp_txt,
        "projects": proj_txt,
        "education": edu_txt,
        "certifications": cert_txt,
    }


def resume_to_text(resume: ResumeSchema) -> str:
    sections = _resume_sections_map(resume)
    parts = [v.strip() for v in sections.values() if v and v.strip()]
    return "\n\n".join(parts)


class EmbeddingCache:
    """Bounded LRU cache for text embeddings to make live UI rescoring instant."""

    def __init__(self, max_size: int = 512) -> None:
        self._store: OrderedDict[str, np.ndarray] = OrderedDict()
        self._max_size = max_size

    def get(self, key: str) -> np.ndarray | None:
        val = self._store.get(key)
        if val is not None:
            self._store.move_to_end(key)
        return val

    def put(self, key: str, value: np.ndarray) -> None:
        self._store[key] = value
        self._store.move_to_end(key)
        if len(self._store) > self._max_size:
            self._store.popitem(last=False)


_embedding_cache = EmbeddingCache()
_local_st_model: object | None = None
_local_st_model_name: str | None = None


def _load_local_sentence_transformer(model_name: str) -> object:
    global _local_st_model, _local_st_model_name
    if _local_st_model is not None and _local_st_model_name == model_name:
        return _local_st_model

    # Force PyTorch-only backend to skip TensorFlow/Keras cold imports
    os.environ.setdefault("USE_TF", "0")
    os.environ.setdefault("TRANSFORMERS_NO_TF", "1")
    os.environ.setdefault("USE_TORCH", "1")

    from sentence_transformers import SentenceTransformer

    logger.info("Loading local sentence-transformer model", extra={"extra_data": {"model": model_name}})
    model = SentenceTransformer(model_name, device="cpu")
    _local_st_model = model
    _local_st_model_name = model_name
    return model


def _cache_key(provider: str, model: str, text: str) -> str:
    digest = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()
    return f"{provider}:{model}:{digest}"


async def embed_texts(
    texts: list[str],
    *,
    embedding_provider: EmbeddingProviderName | None = None,
    gemini_api_key_override: str | None = None,
    settings: Settings | None = None,
) -> tuple[np.ndarray, str]:
    """Compute normalized dense embeddings via local sentence-transformers or Gemini API."""
    cfg = settings or get_settings()
    provider: EmbeddingProviderName = embedding_provider or cfg.embedding_provider
    clean_texts = [t.strip() if t and t.strip() else " " for t in texts]
    if not clean_texts:
        return np.zeros((0, 1), dtype=np.float32), provider

    model_id = cfg.embedding_model if provider == "local" else cfg.gemini_embedding_model
    results: list[np.ndarray | None] = [None] * len(clean_texts)
    missing_indices: list[int] = []
    missing_texts: list[str] = []

    for idx, txt in enumerate(clean_texts):
        key = _cache_key(provider, model_id, txt)
        cached = _embedding_cache.get(key)
        if cached is not None:
            results[idx] = cached
        else:
            missing_indices.append(idx)
            missing_texts.append(txt)

    if missing_texts:
        if provider == "gemini":
            api_key = (gemini_api_key_override or "").strip() or cfg.gemini_api_key.strip()
            if not api_key:
                raise ProviderConfigurationError(
                    "Gemini Embeddings API selected, but GEMINI_API_KEY is missing. Set it in .env/Settings or switch to local embeddings."
                )
            vectors = await _embed_with_gemini(missing_texts, api_key=api_key, model_name=model_id)
        else:
            vectors = await _embed_with_local_st(missing_texts, model_name=model_id)

        for idx, vec in zip(missing_indices, vectors):
            norm = np.linalg.norm(vec)
            unit = (vec / norm) if norm > 0 else vec
            results[idx] = unit.astype(np.float32)
            _embedding_cache.put(_cache_key(provider, model_id, clean_texts[idx]), results[idx])

    stacked = np.vstack([r for r in results if r is not None])
    return stacked, provider


async def _embed_with_local_st(texts: list[str], model_name: str) -> list[np.ndarray]:
    def _encode() -> list[np.ndarray]:
        model = _load_local_sentence_transformer(model_name)
        arr = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)  # type: ignore[attr-defined]
        return [np.asarray(row, dtype=np.float32) for row in arr]

    try:
        return await asyncio.to_thread(_encode)
    except Exception as exc:
        raise ProviderUpstreamError(
            f"Local sentence-transformers embedding failed ({model_name}): {exc}"
        ) from exc


async def _embed_with_gemini(texts: list[str], api_key: str, model_name: str) -> list[np.ndarray]:
    from google import genai

    def _call() -> list[np.ndarray]:
        client = genai.Client(api_key=api_key)
        candidate_models = [model_name]
        if model_name == "text-embedding-004":
            candidate_models.append("gemini-embedding-001")

        last_err: Exception | None = None
        for candidate in candidate_models:
            try:
                response = client.models.embed_content(model=candidate, contents=texts)
                embeddings = getattr(response, "embeddings", None) or []
                return [np.asarray(item.values, dtype=np.float32) for item in embeddings]
            except Exception as err:
                last_err = err
                if "not found" in str(err).lower() or "404" in str(err).lower():
                    continue
                raise
        if last_err:
            raise last_err
        return []

    try:
        return await asyncio.to_thread(_call)
    except Exception as exc:
        raise ProviderUpstreamError(f"Gemini embedding request failed: {exc}") from exc


def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    denom = float(np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / denom)


async def extract_jd_analysis(
    job_description: str,
    llm_provider: LLMProvider,
    *,
    company_override: str | None = None,
    role_override: str | None = None,
) -> JDAnalysis:
    """Use the active LLMProvider to extract structured JD requirements."""
    user_prompt = (
        "Analyze this Job Description and extract its role title, company name, seniority level, "
        "must-have skills, nice-to-have skills, key responsibilities, and domain keywords.\n\n"
        f"JOB_DESCRIPTION:\n{job_description.strip()}"
    )
    analysis = await llm_provider.generate_json(
        system_prompt=JD_EXTRACT_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema_model=JDAnalysis,
        temperature=0.1,
    )
    if company_override and company_override.strip():
        analysis.company_name = company_override.strip()
    if role_override and role_override.strip():
        analysis.role_title = role_override.strip()
    return analysis


def compute_keyword_coverage(
    resume: ResumeSchema,
    jd_analysis: JDAnalysis,
) -> tuple[float, list[SkillMatchItem], list[str], list[str], list[str], list[str], list[str], list[str]]:
    """Evaluate exact + synonym-normalized keyword coverage against JD skills."""
    sections = _resume_sections_map(resume)
    sections_lower = {name: txt.lower() for name, txt in sections.items()}

    seen_canonicals: set[str] = set()
    targets: list[tuple[str, str]] = []  # (skill_label, category)

    for skill in jd_analysis.must_have_skills:
        clean = skill.strip()
        canon = canonicalize_skill(clean)
        if clean and canon not in seen_canonicals:
            seen_canonicals.add(canon)
            targets.append((clean, "must_have"))

    for skill in jd_analysis.nice_to_have_skills:
        clean = skill.strip()
        canon = canonicalize_skill(clean)
        if clean and canon not in seen_canonicals:
            seen_canonicals.add(canon)
            targets.append((clean, "nice_to_have"))

    if not targets:
        for kw in jd_analysis.domain_keywords:
            clean = kw.strip()
            canon = canonicalize_skill(clean)
            if clean and canon not in seen_canonicals:
                seen_canonicals.add(canon)
                targets.append((clean, "must_have"))

    skill_details: list[SkillMatchItem] = []
    matched_skills: list[str] = []
    missing_skills: list[str] = []
    matched_must: list[str] = []
    missing_must: list[str] = []
    matched_nice: list[str] = []
    missing_nice: list[str] = []

    total_weight = 0.0
    matched_weight = 0.0

    for label, category in targets:
        variants = expand_skill_variants(label)
        matched_in: list[str] = []
        for section_name, section_lower in sections_lower.items():
            if any(text_contains_term(section_lower, var) for var in variants):
                matched_in.append(section_name)

        is_matched = len(matched_in) > 0
        weight = 2.0 if category == "must_have" else 1.0
        total_weight += weight
        if is_matched:
            matched_weight += weight
            matched_skills.append(label)
            if category == "must_have":
                matched_must.append(label)
            else:
                matched_nice.append(label)
        else:
            missing_skills.append(label)
            if category == "must_have":
                missing_must.append(label)
            else:
                missing_nice.append(label)

        skill_details.append(
            SkillMatchItem(
                skill=label,
                canonical=canonicalize_skill(label),
                category="must_have" if category == "must_have" else "nice_to_have",
                matched=is_matched,
                matched_in=matched_in,
            )
        )

    keyword_score = (matched_weight / total_weight * 100.0) if total_weight > 0 else 0.0
    keyword_score = round(max(0.0, min(100.0, keyword_score)), 1)
    return (
        keyword_score,
        skill_details,
        matched_skills,
        missing_skills,
        matched_must,
        missing_must,
        matched_nice,
        missing_nice,
    )


def _calibrate_cosine_to_percent(raw_cos: float) -> float:
    """Map dense embedding cosine similarity onto a clean 0-100% ATS semantic score."""
    # Typical sentence-transformer cosine similarity for resumes vs JDs spans ~0.12 to ~0.78
    calibrated = (raw_cos - 0.12) / (0.78 - 0.12) * 100.0
    return round(max(0.0, min(100.0, calibrated)), 1)


async def score_resume_against_jd(
    resume: ResumeSchema,
    jd_analysis: JDAnalysis,
    job_description: str,
    *,
    embedding_provider: EmbeddingProviderName | None = None,
    gemini_api_key_override: str | None = None,
    settings: Settings | None = None,
) -> ATSScoreBreakdown:
    """
    Compute the hybrid ATS Match Score (0-100%):
    - 50% Exact + synonym-normalized keyword coverage
    - 50% Semantic embedding cosine similarity (local all-MiniLM-L6-v2 or Gemini embeddings)
    """
    (
        keyword_score,
        skill_details,
        matched_skills,
        missing_skills,
        matched_must,
        missing_must,
        matched_nice,
        missing_nice,
    ) = compute_keyword_coverage(resume, jd_analysis)

    # Gather resume semantic chunks (experience bullets, project bullets, summary)
    resume_chunks: list[str] = []
    if resume.summary.strip():
        resume_chunks.append(resume.summary.strip())
    for exp in resume.experience:
        block = f"{exp.role} at {exp.company}: " + " ".join(exp.bullets)
        if block.strip():
            resume_chunks.append(block.strip())
    for proj in resume.projects:
        block = f"{proj.name} ({', '.join(proj.tech_stack)}): " + " ".join(proj.bullets)
        if block.strip():
            resume_chunks.append(block.strip())

    skills_txt = "\n".join(
        f"{cat.category}: {', '.join(cat.items)}" for cat in resume.skills if cat.items
    )
    body_parts = [*resume_chunks]
    if skills_txt.strip():
        body_parts.append(f"Technical Skills:\n{skills_txt.strip()}")

    full_resume_body = "\n".join(body_parts) or resume_to_text(resume) or "empty resume"

    # JD targets: full JD + key responsibilities
    jd_core = "\n".join(
        filter(
            None,
            [
                f"Role: {jd_analysis.role_title}",
                "Must-have skills: " + ", ".join(jd_analysis.must_have_skills),
                "Responsibilities: " + " ".join(jd_analysis.key_responsibilities),
                job_description.strip()[:2500],
            ],
        )
    )
    resp_chunks = [r.strip() for r in jd_analysis.key_responsibilities if r.strip()][:8]

    all_texts = [full_resume_body, jd_core] + resume_chunks + resp_chunks
    vectors, active_emb_provider = await embed_texts(
        all_texts,
        embedding_provider=embedding_provider,
        gemini_api_key_override=gemini_api_key_override,
        settings=settings,
    )

    resume_vec = vectors[0]
    jd_vec = vectors[1]
    res_chunk_vecs = vectors[2 : 2 + len(resume_chunks)]
    resp_vecs = vectors[2 + len(resume_chunks) :]

    doc_sim = cosine_similarity(resume_vec, jd_vec)

    if len(res_chunk_vecs) > 0 and len(resp_vecs) > 0:
        # For each JD responsibility, find the strongest matching resume experience/project chunk
        best_per_resp = [
            max(cosine_similarity(r_vec, chunk_vec) for chunk_vec in res_chunk_vecs)
            for r_vec in resp_vecs
        ]
        resp_sim = float(np.mean(best_per_resp))
        combined_sim = 0.55 * doc_sim + 0.45 * resp_sim
    else:
        combined_sim = doc_sim

    semantic_score = _calibrate_cosine_to_percent(combined_sim)
    overall_score = round(0.5 * keyword_score + 0.5 * semantic_score, 1)

    return ATSScoreBreakdown(
        overall_score=overall_score,
        keyword_score=keyword_score,
        semantic_score=semantic_score,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        matched_must_have=matched_must,
        missing_must_have=missing_must,
        matched_nice_to_have=matched_nice,
        missing_nice_to_have=missing_nice,
        skill_details=skill_details,
        keyword_coverage_count=len(matched_skills),
        total_jd_skills=len(skill_details),
        embedding_provider=active_emb_provider,
    )


async def score_text_chunks_against_query(
    chunks: Iterable[str],
    query: str,
    *,
    embedding_provider: EmbeddingProviderName | None = None,
    gemini_api_key_override: str | None = None,
    settings: Settings | None = None,
) -> list[float]:
    """Helper to rank candidate bullets/projects by semantic cosine similarity to the JD."""
    chunk_list = list(chunks)
    if not chunk_list:
        return []
    vectors, _ = await embed_texts(
        [query] + chunk_list,
        embedding_provider=embedding_provider,
        gemini_api_key_override=gemini_api_key_override,
        settings=settings,
    )
    query_vec = vectors[0]
    return [max(0.0, cosine_similarity(query_vec, vec)) for vec in vectors[1:]]
