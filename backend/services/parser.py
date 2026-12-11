from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Literal
from uuid import uuid4

from core.exceptions import ResumeParseError
from core.logging import get_logger
from core.text_utils import sanitize_ascii_text, sanitize_resume_ascii
from schemas.resume import ParsedResumeResponse, ResumeSchema
from services.llm_provider import LLMProvider

logger = get_logger(__name__)

PARSE_SYSTEM_PROMPT = """You are an exact, zero-hallucination Resume Parsing Engine.
Convert raw extracted resume text into the target JSON structure.

STRICT PARSING RULES:
1. Extract ONLY facts, metrics, tools, dates, degrees, certifications, and bullets explicitly present in the raw resume text.
2. NEVER invent, embellish, infer, or add skills, tools, companies, dates, or numbers that are not explicitly in the source text.
3. Keep each experience bullet and project bullet as faithful and verbatim as possible to the source text (fixing only broken line wraps or hyphenation artifacts from PDF extraction).
4. Group technical/domain skills cleanly under their category headings if present (e.g., "Languages", "Frameworks", "Cloud & DevOps"), or under "Technical Skills" if uncategorized.
5. Extract contact info accurately (full_name, email, phone, location, linkedin, github, portfolio, other_links).
6. If a section (such as summary, projects, or certifications) does not appear in the resume, leave it as "" or [].
"""


def _clean_extracted_text(text: str) -> str:
    # Fix soft hyphens and PDF line-wrap artifacts
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _detect_multicolumn_or_tables(blocks: list[tuple[float, float, float, float, str, int, int]], page_width: float) -> bool:
    """Detect if PDF blocks indicate a multi-column layout where naive reading order can scramble."""
    text_blocks = [b for b in blocks if len(b) >= 5 and str(b[4]).strip()]
    if len(text_blocks) < 6 or page_width <= 0:
        return False

    midpoint = page_width * 0.48
    left_blocks = [b for b in text_blocks if b[2] < midpoint + 35]
    right_blocks = [b for b in text_blocks if b[0] > midpoint - 35]

    if len(left_blocks) >= 3 and len(right_blocks) >= 3:
        # Check vertical y-overlap between left and right column blocks
        overlaps = 0
        for lb in left_blocks:
            for rb in right_blocks:
                if min(lb[3], rb[3]) - max(lb[1], rb[1]) > 8:
                    overlaps += 1
                    break
        if overlaps >= 2:
            return True
    return False


def _extract_with_pymupdf(file_bytes: bytes) -> tuple[str, int, bool, list[str]]:
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz

    warnings: list[str] = []
    pages_text: list[str] = []
    needs_fallback = False

    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        page_count = len(doc)
        if page_count == 0:
            raise ResumeParseError("Uploaded PDF contains zero pages.")

        for page in doc:
            blocks = page.get_text("blocks")
            if _detect_multicolumn_or_tables(blocks, page.rect.width):
                needs_fallback = True
            # Reading-order block sorting (top-to-bottom, left-to-right within band)
            text_blocks = [b for b in blocks if len(b) >= 5 and str(b[4]).strip()]
            text_blocks.sort(key=lambda b: (round(float(b[1]) / 12.0), float(b[0])))
            page_content = "\n".join(str(b[4]).strip() for b in text_blocks)
            if not page_content.strip():
                page_content = page.get_text("text") or ""
            pages_text.append(page_content)

    combined = _clean_extracted_text("\n\n".join(pages_text))
    if len(combined) < 120:
        needs_fallback = True
        warnings.append("Primary PDF pass yielded sparse text; invoked pdfplumber layout fallback.")
    elif needs_fallback:
        warnings.append("Detected multi-column or tabular PDF layout; cross-checked with pdfplumber.")

    return combined, page_count, needs_fallback, warnings


def _extract_with_pdfplumber(file_bytes: bytes) -> tuple[str, int]:
    import pdfplumber

    pages_text: list[str] = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        page_count = len(pdf.pages)
        for page in pdf.pages:
            chunks: list[str] = []

            # Column-aware split if page clearly splits down the middle with clean gutter
            words = page.extract_words() or []
            gutter_split = _find_vertical_gutter(words, page.width)
            if gutter_split is not None:
                left_crop = page.crop((0, 0, gutter_split, page.height))
                right_crop = page.crop((gutter_split, 0, page.width, page.height))
                left_txt = left_crop.extract_text(x_tolerance=2, y_tolerance=3) or ""
                right_txt = right_crop.extract_text(x_tolerance=2, y_tolerance=3) or ""
                if left_txt.strip():
                    chunks.append(left_txt.strip())
                if right_txt.strip():
                    chunks.append(right_txt.strip())
            else:
                text = page.extract_text(layout=False, x_tolerance=2, y_tolerance=3) or ""
                if text.strip():
                    chunks.append(text.strip())

            # Append structured table cells if tables contain additional text not captured
            tables = page.extract_tables() or []
            for table in tables:
                for row in table:
                    row_cells = [cell.strip() for cell in row if cell and cell.strip()]
                    if row_cells:
                        line = " | ".join(row_cells)
                        if line not in "\n".join(chunks):
                            chunks.append(line)

            pages_text.append("\n".join(chunks))

    return _clean_extracted_text("\n\n".join(pages_text)), page_count


def _find_vertical_gutter(words: list[dict[str, object]], page_width: float) -> float | None:
    """Identify an empty vertical column gutter near the page center for 2-column PDFs."""
    if len(words) < 30 or page_width <= 0:
        return None
    band_start = page_width * 0.25
    band_end = page_width * 0.55
    step = 4.0
    best_x: float | None = None
    best_width = 0.0
    current_start: float | None = None

    x = band_start
    while x <= band_end:
        hits = 0
        for w in words:
            x0 = float(w.get("x0", 0.0))
            x1 = float(w.get("x1", 0.0))
            if x0 <= x <= x1:
                hits += 1
        if hits <= 1:
            if current_start is None:
                current_start = x
        else:
            if current_start is not None:
                span = x - current_start
                if span > best_width:
                    best_width = span
                    best_x = current_start + span / 2.0
                current_start = None
        x += step

    if current_start is not None:
        span = band_end - current_start
        if span > best_width:
            best_width = span
            best_x = current_start + span / 2.0

    return best_x if best_width >= 10.0 else None


def extract_pdf_text(file_bytes: bytes) -> tuple[str, int, str, list[str]]:
    """Extract PDF text using PyMuPDF primarily, with pdfplumber fallback for multi-column/tables."""
    try:
        pymupdf_text, page_count, needs_fallback, warnings = _extract_with_pymupdf(file_bytes)
    except ResumeParseError:
        raise
    except Exception as exc:
        logger.warning("PyMuPDF extraction failed; trying pdfplumber fallback", extra={"extra_data": {"error": str(exc)}})
        pymupdf_text = ""
        page_count = 0
        needs_fallback = True
        warnings = ["PyMuPDF failed on this PDF; used pdfplumber fallback."]

    if not needs_fallback and len(pymupdf_text) >= 120:
        return pymupdf_text, page_count, "pymupdf", warnings

    try:
        plumber_text, plumber_pages = _extract_with_pdfplumber(file_bytes)
        final_pages = page_count or plumber_pages
        if len(plumber_text) >= len(pymupdf_text) * 0.85 and plumber_text:
            engine = "pdfplumber" if not pymupdf_text else "pymupdf+pdfplumber"
            return plumber_text, final_pages, engine, warnings
        if pymupdf_text:
            return pymupdf_text, final_pages, "pymupdf", warnings
    except Exception as exc:
        warnings.append(f"pdfplumber fallback encountered an error: {exc}")

    if not pymupdf_text:
        raise ResumeParseError(
            "Unable to extract readable text from this PDF. If it is a scanned image PDF, export a text-selectable PDF or DOCX."
        )
    return pymupdf_text, page_count, "pymupdf", warnings


def extract_docx_text(file_bytes: bytes) -> tuple[str, int, str, list[str]]:
    """Extract text from .docx paragraphs and tables in true document reading order."""
    from docx import Document
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = Document(io.BytesIO(file_bytes))
    except Exception as exc:
        raise ResumeParseError(f"Invalid or corrupted DOCX file: {exc}") from exc

    lines: list[str] = []
    # Header/footer text (often holds contact info in Word templates)
    for section in doc.sections:
        for hdr_para in section.header.paragraphs:
            txt = hdr_para.text.strip()
            if txt and txt not in lines:
                lines.append(txt)

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            para = Paragraph(child, doc)
            txt = para.text.strip()
            if txt:
                lines.append(txt)
        elif isinstance(child, CT_Tbl):
            table = Table(child, doc)
            for row in table.rows:
                seen_cells: set[str] = set()
                row_parts: list[str] = []
                for cell in row.cells:
                    cell_txt = "\n".join(p.text.strip() for p in cell.paragraphs if p.text.strip())
                    if cell_txt and cell_txt not in seen_cells:
                        seen_cells.add(cell_txt)
                        row_parts.append(cell_txt)
                if row_parts:
                    lines.append(" | ".join(row_parts))

    combined = _clean_extracted_text("\n".join(lines))
    if len(combined) < 40:
        raise ResumeParseError("Uploaded DOCX file appears to contain no readable resume text.")

    estimated_pages = max(1, round(len(combined.splitlines()) / 48))
    return combined, estimated_pages, "python-docx", []


def extract_raw_text(filename: str, file_bytes: bytes) -> tuple[str, int, str, list[str], Literal["pdf", "docx"]]:
    ext = Path(filename or "").suffix.lower()
    if ext == ".pdf":
        text, pages, engine, warnings = extract_pdf_text(file_bytes)
        return text, pages, engine, warnings, "pdf"
    if ext == ".docx":
        text, pages, engine, warnings = extract_docx_text(file_bytes)
        return text, pages, engine, warnings, "docx"
    raise ResumeParseError(
        f"Unsupported file format '{ext or 'unknown'}'. Only .pdf and .docx resumes are supported."
    )


def ensure_resume_ids(resume: ResumeSchema) -> ResumeSchema:
    """Guarantee stable unique non-empty IDs on all repeated resume sections."""
    seen: set[str] = set()

    def _unique(current: str | None, prefix: str) -> str:
        val = (current or "").strip()
        if not val or val in seen:
            val = f"{prefix}_{uuid4().hex[:8]}"
        seen.add(val)
        return val

    for exp in resume.experience:
        exp.id = _unique(exp.id, "exp")
        exp.bullets = [b.strip() for b in exp.bullets if b and b.strip()]
    for proj in resume.projects:
        proj.id = _unique(proj.id, "proj")
        proj.bullets = [b.strip() for b in proj.bullets if b and b.strip()]
    for edu in resume.education:
        edu.id = _unique(edu.id, "edu")
    for cert in resume.certifications:
        cert.id = _unique(cert.id, "cert")
    return resume


async def parse_resume_file(
    filename: str,
    file_bytes: bytes,
    llm_provider: LLMProvider,
) -> tuple[ParsedResumeResponse, Literal["pdf", "docx"]]:
    """Extract raw text from PDF/DOCX and normalize it into ResumeSchema via the LLM."""
    raw_text, page_count, engine, warnings, file_type = extract_raw_text(filename, file_bytes)
    user_prompt = (
        "Parse the following raw resume text into the exact ResumeSchema JSON.\n"
        "Preserve all experience bullets, project bullets, skills, education, certifications, and contact fields verbatim.\n\n"
        f"RAW_RESUME_TEXT:\n{raw_text}"
    )
    structured = await llm_provider.generate_json(
        system_prompt=PARSE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema_model=ResumeSchema,
        temperature=0.05,
    )
    structured = sanitize_resume_ascii(ensure_resume_ids(structured))
    clean_raw = sanitize_ascii_text(raw_text, preserve_newlines=True) or raw_text
    response = ParsedResumeResponse(
        resume=structured,
        raw_text=clean_raw,
        extraction_engine=engine,
        page_count=page_count,
        warnings=warnings,
    )
    return response, file_type
