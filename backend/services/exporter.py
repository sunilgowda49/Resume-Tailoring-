from __future__ import annotations

import html
import io
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from core.exceptions import ExportError
from core.logging import get_logger
from core.text_utils import sanitize_resume_ascii
from schemas.resume import ResumeSchema

logger = get_logger(__name__)

PDFEngineChoice = Literal["auto", "typst", "weasyprint"]


@dataclass(frozen=True)
class _LayoutTier:
    margin_x_in: float
    margin_y_in: float
    name_pt: float
    contact_pt: float
    header_pt: float
    body_pt: float
    leading_pt: float
    section_before_pt: float
    section_after_pt: float
    bullet_after_pt: float
    entry_gap_pt: float
    compact_certs: bool
    compact_edu: bool


_ONE_PAGE_TIERS: list[_LayoutTier] = [
    _LayoutTier(0.46, 0.42, 16.0, 9.0, 11.0, 10.0, 12.6, 6.0, 2.0, 1.8, 2.5, False, False),
    _LayoutTier(0.43, 0.40, 15.5, 8.8, 11.0, 10.0, 12.0, 4.5, 1.5, 1.2, 1.5, True, False),
    _LayoutTier(0.40, 0.38, 15.0, 8.5, 11.0, 9.5, 11.4, 4.0, 1.2, 1.0, 1.0, True, True),
    _LayoutTier(0.40, 0.36, 14.5, 8.4, 10.5, 9.0, 10.8, 3.2, 1.0, 0.8, 0.8, True, True),
    _LayoutTier(0.38, 0.34, 14.0, 8.0, 10.0, 8.5, 10.2, 2.5, 0.8, 0.5, 0.5, True, True),
]


def is_typst_cli_available() -> bool:
    return shutil.which("typst") is not None


@lru_cache(maxsize=1)
def is_weasyprint_available() -> bool:
    try:
        import weasyprint  # noqa: F401
        from weasyprint import HTML  # noqa: F401
        return True
    except Exception:
        return False


def _contact_items(resume: ResumeSchema) -> list[str]:
    c = resume.contact
    parts: list[str] = []
    for val in (c.email, c.phone, c.location, c.linkedin, c.github, c.portfolio):
        if val and val.strip():
            parts.append(val.strip())
    for extra in c.other_links:
        if extra and extra.strip():
            parts.append(extra.strip())
    return parts


def _escape_typst(text: str) -> str:
    """Escape Typst markup/code characters cleanly so symbols like $, #, @, * never break compilation."""
    if not text:
        return ""
    replacements = [
        ("\\", "\\\\"),
        ("#", "\\#"),
        ("$", "\\$"),
        ("@", "\\@"),
        ("<", "\\<"),
        (">", "\\>"),
        ("*", "\\*"),
        ("_", "\\_"),
        ("[", "\\["),
        ("]", "\\]"),
        ("`", "\\`"),
        ("~", "\\~"),
    ]
    out = text
    for src, dst in replacements:
        out = out.replace(src, dst)
    out = re.sub(r"(?m)^(=+)", lambda m: "\\" + m.group(1), out)
    return out


def render_typst_source(resume: ResumeSchema) -> str:
    """Generate a crisp 1-page single-column ATS Typst source document using clean ASCII punctuation."""
    clean = sanitize_resume_ascii(resume)
    lines: list[str] = [
        '#set page(paper: "us-letter", margin: (x: 0.45in, y: 0.42in))',
        '#set text(font: ("Inter", "Liberation Sans", "DejaVu Sans", "Arial"), size: 10pt, fill: rgb("#111827"))',
        '#set par(leading: 0.48em, justify: false)',
        "",
        "#let section_header(title) = [",
        "  #v(5pt)",
        '  #text(size: 11pt, weight: "bold", tracking: 0.6pt, fill: rgb("#0f172a"))[#upper(title)]',
        "  #v(-5pt)",
        '  #line(length: 100%, stroke: 0.75pt + rgb("#334155"))',
        "  #v(2pt)",
        "]",
        "",
    ]

    full_name = _escape_typst(clean.contact.full_name or "Candidate Resume")
    lines.append(f'#align(center)[#text(size: 16pt, weight: "bold", fill: rgb("#0f172a"))[{full_name}]]')
    contacts = [_escape_typst(item) for item in _contact_items(clean)]
    if contacts:
        lines.append("#v(-3pt)")
        lines.append(f'#align(center)[#text(size: 8.8pt, fill: rgb("#475569"))[{"  |  ".join(contacts)}]]')

    if clean.summary.strip():
        lines.append("#section_header[Professional Summary]")
        lines.append(_escape_typst(clean.summary.strip()))

    non_empty_skills = [s for s in clean.skills if s.items]
    if non_empty_skills:
        lines.append("#section_header[Technical Skills]")
        for cat in non_empty_skills:
            cat_name = _escape_typst(cat.category or "Skills")
            items_txt = _escape_typst(", ".join(cat.items))
            lines.append(f"*{cat_name}:* {items_txt} \\")

    if clean.experience:
        lines.append("#section_header[Experience]")
        for exp in clean.experience:
            role_company = _escape_typst(
                f"{exp.role} - {exp.company}" if exp.role and exp.company else (exp.role or exp.company)
            )
            right_meta_parts = [p for p in [exp.location, " - ".join(filter(None, [exp.start_date, exp.end_date]))] if p]
            right_meta = _escape_typst(" | ".join(right_meta_parts))
            lines.append(
                f'#grid(columns: (1fr, auto), align: (left, right))[*#text(size: 10pt)[{role_company}]*][#text(size: 9pt, fill: rgb("#475569"))[{right_meta}]]'
            )
            if exp.bullets:
                lines.append("#v(-2pt)")
                for b in exp.bullets:
                    lines.append(f"- {_escape_typst(b)}")
            lines.append("#v(2pt)")

    if clean.projects:
        lines.append("#section_header[Projects]")
        for proj in clean.projects:
            stack = ", ".join(proj.tech_stack) if proj.tech_stack else proj.role_or_tech
            title = _escape_typst(proj.name)
            stack_esc = _escape_typst(stack)
            date_str = _escape_typst(" - ".join(filter(None, [proj.start_date, proj.end_date])))
            left_part = f"*{title}*" + (f" | #text(style: \"italic\", fill: rgb(\"#334155\"))[{stack_esc}]" if stack_esc else "")
            lines.append(
                f'#grid(columns: (1fr, auto), align: (left, right))[{left_part}][#text(size: 9pt, fill: rgb("#475569"))[{date_str}]]'
            )
            if proj.bullets:
                lines.append("#v(-2pt)")
                for b in proj.bullets:
                    lines.append(f"- {_escape_typst(b)}")
            lines.append("#v(2pt)")

    if clean.education:
        lines.append("#section_header[Education]")
        for edu in clean.education:
            degree_str = " in ".join(filter(None, [edu.degree, edu.field_of_study]))
            left = _escape_typst(" - ".join(filter(None, [degree_str, edu.institution])))
            right_parts = [p for p in [edu.graduation_date, f"GPA: {edu.gpa}" if edu.gpa else ""] if p]
            right = _escape_typst(" | ".join(right_parts))
            lines.append(
                f'#grid(columns: (1fr, auto), align: (left, right))[*{left}*][#text(size: 9pt, fill: rgb("#475569"))[{right}]]'
            )

    if clean.certifications:
        lines.append("#section_header[Certifications]")
        for cert in clean.certifications:
            parts = [p for p in [cert.name, cert.issuer, cert.date] if p]
            lines.append(f"- {_escape_typst(' - '.join(parts))}")

    return "\n".join(lines)


def _export_pdf_typst(resume: ResumeSchema) -> bytes:
    typst_bin = shutil.which("typst")
    if not typst_bin:
        raise ExportError("Typst CLI is not installed on PATH.")

    source = render_typst_source(resume)
    with tempfile.TemporaryDirectory() as tmpdir:
        in_path = Path(tmpdir) / "resume.typ"
        out_path = Path(tmpdir) / "resume.pdf"
        in_path.write_text(source, encoding="utf-8")
        proc = subprocess.run(
            [typst_bin, "compile", str(in_path), str(out_path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if proc.returncode != 0 or not out_path.exists():
            raise ExportError(f"Typst compilation failed: {proc.stderr.strip() or proc.stdout.strip()}")
        return out_path.read_bytes()


def render_ats_html(resume: ResumeSchema) -> str:
    """Generate a clean semantic HTML5/CSS template for WeasyPrint 1-page ATS PDF export."""
    clean = sanitize_resume_ascii(resume)
    esc = html.escape
    contacts_html = " &nbsp;|&nbsp; ".join(esc(item) for item in _contact_items(clean))

    summary_html = ""
    if clean.summary.strip():
        summary_html = f"""
        <section>
          <h2>Professional Summary</h2>
          <p class="summary">{esc(clean.summary.strip())}</p>
        </section>
        """

    skills_items = [s for s in clean.skills if s.items]
    skills_html = ""
    if skills_items:
        rows = "".join(
            f'<div class="skill-row"><strong>{esc(cat.category or "Skills")}:</strong> {esc(", ".join(cat.items))}</div>'
            for cat in skills_items
        )
        skills_html = f"""
        <section>
          <h2>Technical Skills</h2>
          {rows}
        </section>
        """

    exp_html = ""
    if clean.experience:
        blocks: list[str] = []
        for exp in clean.experience:
            title = " - ".join(filter(None, [exp.role, exp.company]))
            dates = " - ".join(filter(None, [exp.start_date, exp.end_date]))
            meta = " | ".join(filter(None, [exp.location, dates]))
            bullets = "".join(f"<li>{esc(b)}</li>" for b in exp.bullets)
            blocks.append(
                f"""
                <div class="entry">
                  <div class="entry-header">
                    <span class="entry-title">{esc(title)}</span>
                    <span class="entry-meta">{esc(meta)}</span>
                  </div>
                  <ul>{bullets}</ul>
                </div>
                """
            )
        exp_html = f"<section><h2>Experience</h2>{''.join(blocks)}</section>"

    proj_html = ""
    if clean.projects:
        blocks = []
        for proj in clean.projects:
            stack = ", ".join(proj.tech_stack) if proj.tech_stack else proj.role_or_tech
            dates = " - ".join(filter(None, [proj.start_date, proj.end_date]))
            bullets = "".join(f"<li>{esc(b)}</li>" for b in proj.bullets)
            stack_span = f' <span class="proj-stack">| {esc(stack)}</span>' if stack else ""
            blocks.append(
                f"""
                <div class="entry">
                  <div class="entry-header">
                    <span class="entry-title">{esc(proj.name)}{stack_span}</span>
                    <span class="entry-meta">{esc(dates)}</span>
                  </div>
                  <ul>{bullets}</ul>
                </div>
                """
            )
        proj_html = f"<section><h2>Projects</h2>{''.join(blocks)}</section>"

    edu_html = ""
    if clean.education:
        blocks = []
        for edu in clean.education:
            degree_str = " in ".join(filter(None, [edu.degree, edu.field_of_study]))
            title = " - ".join(filter(None, [degree_str, edu.institution]))
            right = " | ".join(filter(None, [edu.graduation_date, f"GPA: {edu.gpa}" if edu.gpa else ""]))
            blocks.append(
                f"""
                <div class="entry-header edu-row">
                  <span class="entry-title">{esc(title)}</span>
                  <span class="entry-meta">{esc(right)}</span>
                </div>
                """
            )
        edu_html = f"<section><h2>Education</h2>{''.join(blocks)}</section>"

    cert_html = ""
    if clean.certifications:
        items = "".join(
            f"<li>{esc(' - '.join(filter(None, [c.name, c.issuer, c.date])))}</li>"
            for c in clean.certifications
        )
        cert_html = f"<section><h2>Certifications</h2><ul>{items}</ul></section>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{esc(clean.contact.full_name or "Resume")}</title>
<style>
  @page {{
    size: letter;
    margin: 0.42in 0.45in;
  }}
  * {{
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }}
  body {{
    font-family: Arial, Calibri, "Inter", "Helvetica Neue", sans-serif;
    font-size: 10pt;
    line-height: 1.28;
    color: #111827;
  }}
  header {{
    text-align: center;
    margin-bottom: 5pt;
  }}
  h1 {{
    font-size: 16pt;
    font-weight: 700;
    letter-spacing: -0.2pt;
    color: #0f172a;
    margin-bottom: 2pt;
  }}
  .contact {{
    font-size: 8.8pt;
    color: #475569;
  }}
  section {{
    margin-top: 6pt;
  }}
  h2 {{
    font-size: 11pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5pt;
    color: #0f172a;
    border-bottom: 0.75pt solid #334155;
    padding-bottom: 1.5pt;
    margin-bottom: 3.5pt;
  }}
  .summary {{
    font-size: 10pt;
    color: #1e293b;
  }}
  .skill-row {{
    font-size: 9.8pt;
    margin-bottom: 1.5pt;
  }}
  .entry {{
    margin-bottom: 4pt;
  }}
  .entry-header {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8pt;
  }}
  .entry-title {{
    font-weight: 700;
    font-size: 10pt;
    color: #0f172a;
  }}
  .proj-stack {{
    font-weight: 400;
    font-style: italic;
    color: #334155;
    font-size: 9.5pt;
  }}
  .entry-meta {{
    font-size: 8.8pt;
    color: #475569;
    white-space: nowrap;
  }}
  ul {{
    margin-top: 1.5pt;
    padding-left: 14pt;
  }}
  li {{
    margin-bottom: 1.2pt;
    font-size: 9.8pt;
  }}
  .edu-row {{
    margin-bottom: 2pt;
  }}
</style>
</head>
<body>
  <header>
    <h1>{esc(clean.contact.full_name or "Candidate Resume")}</h1>
    <div class="contact">{contacts_html}</div>
  </header>
  {summary_html}
  {skills_html}
  {exp_html}
  {proj_html}
  {edu_html}
  {cert_html}
</body>
</html>
"""


def _export_pdf_weasyprint(resume: ResumeSchema) -> bytes:
    from weasyprint import HTML

    html_content = render_ats_html(resume)
    return HTML(string=html_content).write_pdf()


def _build_reportlab_pdf_for_tier(clean: ResumeSchema, tier: _LayoutTier) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=tier.margin_x_in * inch,
        rightMargin=tier.margin_x_in * inch,
        topMargin=tier.margin_y_in * inch,
        bottomMargin=tier.margin_y_in * inch,
        title=f"{clean.contact.full_name or 'Resume'} - TailorCV",
    )
    styles = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "NameHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=tier.name_pt,
        leading=tier.name_pt + 2.5,
        alignment=1,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=1.5,
    )
    contact_style = ParagraphStyle(
        "ContactLine",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=tier.contact_pt,
        leading=tier.contact_pt + 2.2,
        alignment=1,
        textColor=colors.HexColor("#475569"),
        spaceAfter=3.5,
    )
    section_style = ParagraphStyle(
        "SectionTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=tier.header_pt,
        leading=tier.header_pt + 2.0,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=tier.section_before_pt,
        spaceAfter=1.5,
        keepWithNext=True,
    )
    body_style = ParagraphStyle(
        "BodyText",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=tier.body_pt,
        leading=tier.leading_pt,
        textColor=colors.HexColor("#111827"),
        spaceAfter=tier.section_after_pt,
    )
    bullet_style = ParagraphStyle(
        "BulletItem",
        parent=body_style,
        leftIndent=10,
        firstLineIndent=-7,
        spaceAfter=tier.bullet_after_pt,
    )
    meta_style = ParagraphStyle(
        "MetaRight",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=max(8.0, tier.body_pt - 1.0),
        leading=tier.leading_pt,
        alignment=2,
        textColor=colors.HexColor("#475569"),
    )

    esc = html.escape
    story: list[object] = []
    story.append(Paragraph(esc(clean.contact.full_name or "Candidate Resume"), name_style))
    contacts = _contact_items(clean)
    if contacts:
        story.append(Paragraph(esc(" | ".join(contacts)), contact_style))

    def _add_section(title: str) -> None:
        story.append(Paragraph(esc(title.upper()), section_style))
        story.append(
            HRFlowable(
                width="100%",
                thickness=0.75,
                color=colors.HexColor("#334155"),
                spaceAfter=tier.section_after_pt + 1.0,
            )
        )

    avail_w = letter[0] - (2.0 * tier.margin_x_in * inch)

    def _header_row(left_markup: str, right_text: str) -> Table:
        col_split = 0.72 if right_text else 0.99
        tbl = Table(
            [[Paragraph(left_markup, body_style), Paragraph(esc(right_text), meta_style)]],
            colWidths=[avail_w * col_split, avail_w * (1.0 - col_split)],
        )
        tbl.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5),
                ]
            )
        )
        return tbl

    if clean.summary.strip():
        _add_section("Professional Summary")
        story.append(Paragraph(esc(clean.summary.strip()), body_style))

    non_empty_skills = [s for s in clean.skills if s.items]
    if non_empty_skills:
        _add_section("Technical Skills")
        for cat in non_empty_skills:
            story.append(
                Paragraph(
                    f"<b>{esc(cat.category or 'Skills')}:</b> {esc(', '.join(cat.items))}",
                    body_style,
                )
            )

    if clean.experience:
        _add_section("Experience")
        for exp in clean.experience:
            title = " - ".join(filter(None, [exp.role, exp.company]))
            dates = " - ".join(filter(None, [exp.start_date, exp.end_date]))
            meta = " | ".join(filter(None, [exp.location, dates]))
            story.append(_header_row(f"<b>{esc(title)}</b>", meta))
            for b in exp.bullets:
                story.append(Paragraph(f"- {esc(b)}", bullet_style))
            story.append(Spacer(1, tier.entry_gap_pt))

    if clean.projects:
        _add_section("Projects")
        for proj in clean.projects:
            stack = ", ".join(proj.tech_stack) if proj.tech_stack else proj.role_or_tech
            left = f"<b>{esc(proj.name)}</b>" + (f" | <i>{esc(stack)}</i>" if stack else "")
            dates = " - ".join(filter(None, [proj.start_date, proj.end_date]))
            story.append(_header_row(left, dates))
            for b in proj.bullets:
                story.append(Paragraph(f"- {esc(b)}", bullet_style))
            story.append(Spacer(1, tier.entry_gap_pt))

    if clean.education:
        _add_section("Education")
        for edu in clean.education:
            degree_str = " in ".join(filter(None, [edu.degree, edu.field_of_study]))
            title = " - ".join(filter(None, [degree_str, edu.institution]))
            right = " | ".join(filter(None, [edu.graduation_date, f"GPA: {edu.gpa}" if edu.gpa else ""]))
            if tier.compact_edu:
                line = f"<b>{esc(title)}</b>" + (f" ({esc(right)})" if right else "")
                story.append(Paragraph(line, body_style))
            else:
                story.append(_header_row(f"<b>{esc(title)}</b>", right))

    if clean.certifications:
        _add_section("Certifications")
        cert_lines = [
            " - ".join(filter(None, [cert.name, cert.issuer, cert.date]))
            for cert in clean.certifications
        ]
        if tier.compact_certs and len(cert_lines) > 2:
            story.append(Paragraph(esc(" | ".join(cert_lines)), body_style))
        else:
            for line in cert_lines:
                story.append(Paragraph(f"- {esc(line)}", bullet_style))

    doc.build(story)
    return buf.getvalue()


def _pdf_page_count(pdf_bytes: bytes) -> int:
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        return len(doc)


def _export_pdf_reportlab(resume: ResumeSchema) -> bytes:
    """
    Pure-Python selectable-text ASCII ATS PDF generator with adaptive 1-page auto-fit.
    Measures exact PDF page count via PyMuPDF and selects the cleanest tier that fits on 1 page.
    """
    clean = sanitize_resume_ascii(resume)
    last_pdf = b""
    for tier in _ONE_PAGE_TIERS:
        last_pdf = _build_reportlab_pdf_for_tier(clean, tier)
        if _pdf_page_count(last_pdf) <= 1:
            return last_pdf
    return last_pdf


def export_pdf(resume: ResumeSchema, engine: PDFEngineChoice = "auto") -> tuple[bytes, str]:
    """
    Generate a crisp, selectable-text 1-page ASCII-clean ATS PDF.
    Preference order for `auto`: Typst CLI (if installed) -> WeasyPrint (if native libs present) -> ReportLab auto-fit.
    """
    clean = sanitize_resume_ascii(resume)

    if engine == "typst":
        return _export_pdf_typst(clean), "typst"

    if engine == "weasyprint":
        try:
            return _export_pdf_weasyprint(clean), "weasyprint"
        except OSError as exc:
            raise ExportError(
                f"WeasyPrint native libraries (Pango/GObject) are not available on this host: {exc}"
            ) from exc
        except Exception as exc:
            raise ExportError(f"WeasyPrint PDF generation failed: {exc}") from exc

    if is_typst_cli_available():
        try:
            return _export_pdf_typst(clean), "typst"
        except Exception as exc:
            logger.warning("Typst export failed in auto mode; checking WeasyPrint", extra={"extra_data": {"error": str(exc)}})

    if is_weasyprint_available():
        try:
            return _export_pdf_weasyprint(clean), "weasyprint"
        except Exception as exc:
            logger.warning(
                "WeasyPrint failed in auto mode; using pure-Python ReportLab ATS PDF renderer",
                extra={"extra_data": {"error": str(exc)}},
            )

    try:
        return _export_pdf_reportlab(clean), "reportlab"
    except Exception as rb_exc:
        raise ExportError(f"PDF export failed across all engines: {rb_exc}") from rb_exc


def export_docx(resume: ResumeSchema) -> bytes:
    """Generate a clean, single-column, ASCII-clean 1-page ATS .docx Word document."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    clean = sanitize_resume_ascii(resume)
    doc = Document()

    for section in doc.sections:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)
        section.top_margin = Inches(0.42)
        section.bottom_margin = Inches(0.40)
        section.left_margin = Inches(0.46)
        section.right_margin = Inches(0.46)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10)
    normal_style.font.color.rgb = RGBColor(0x11, 0x18, 0x27)

    usable_width = Inches(7.58)

    def _add_bottom_border(paragraph: object) -> None:
        pPr = paragraph._p.get_or_add_pPr()  # type: ignore[attr-defined]
        pBdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), "334155")
        pBdr.append(bottom)
        pPr.append(pBdr)

    def _add_section_heading(title: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(5.5)
        p.paragraph_format.space_after = Pt(2.5)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(title.upper())
        run.bold = True
        run.font.size = Pt(11)
        run.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
        _add_bottom_border(p)

    def _add_header_line(left_text: str, right_text: str, italic_suffix: str = "") -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2.5)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.tab_stops.add_tab_stop(usable_width, WD_TAB_ALIGNMENT.RIGHT)
        r_left = p.add_run(left_text)
        r_left.bold = True
        r_left.font.size = Pt(10)
        if italic_suffix:
            r_suf = p.add_run(f" | {italic_suffix}")
            r_suf.italic = True
            r_suf.font.size = Pt(9.5)
            r_suf.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
        if right_text:
            r_right = p.add_run(f"\t{right_text}")
            r_right.font.size = Pt(9)
            r_right.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    def _add_bullet(text: str) -> None:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.line_spacing = 1.08
        run = p.add_run(text)
        run.font.size = Pt(9.8)

    # Name & Contact
    p_name = doc.add_paragraph()
    p_name.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_name.paragraph_format.space_before = Pt(0)
    p_name.paragraph_format.space_after = Pt(1.5)
    r_name = p_name.add_run(clean.contact.full_name or "Candidate Resume")
    r_name.bold = True
    r_name.font.size = Pt(16)
    r_name.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    contacts = _contact_items(clean)
    if contacts:
        p_contact = doc.add_paragraph()
        p_contact.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_contact.paragraph_format.space_after = Pt(3)
        r_c = p_contact.add_run(" | ".join(contacts))
        r_c.font.size = Pt(9)
        r_c.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    if clean.summary.strip():
        _add_section_heading("Professional Summary")
        p_sum = doc.add_paragraph()
        p_sum.paragraph_format.space_after = Pt(2)
        p_sum.paragraph_format.line_spacing = 1.1
        r_s = p_sum.add_run(clean.summary.strip())
        r_s.font.size = Pt(10)

    non_empty_skills = [s for s in clean.skills if s.items]
    if non_empty_skills:
        _add_section_heading("Technical Skills")
        for cat in non_empty_skills:
            p_sk = doc.add_paragraph()
            p_sk.paragraph_format.space_after = Pt(1.2)
            r_cat = p_sk.add_run(f"{cat.category or 'Skills'}: ")
            r_cat.bold = True
            r_cat.font.size = Pt(9.8)
            r_items = p_sk.add_run(", ".join(cat.items))
            r_items.font.size = Pt(9.8)

    if clean.experience:
        _add_section_heading("Experience")
        for exp in clean.experience:
            title = " - ".join(filter(None, [exp.role, exp.company]))
            dates = " - ".join(filter(None, [exp.start_date, exp.end_date]))
            meta = " | ".join(filter(None, [exp.location, dates]))
            _add_header_line(title, meta)
            for bullet in exp.bullets:
                _add_bullet(bullet)

    if clean.projects:
        _add_section_heading("Projects")
        for proj in clean.projects:
            stack = ", ".join(proj.tech_stack) if proj.tech_stack else proj.role_or_tech
            dates = " - ".join(filter(None, [proj.start_date, proj.end_date]))
            _add_header_line(proj.name, dates, italic_suffix=stack)
            for bullet in proj.bullets:
                _add_bullet(bullet)

    if clean.education:
        _add_section_heading("Education")
        for edu in clean.education:
            degree_str = " in ".join(filter(None, [edu.degree, edu.field_of_study]))
            title = " - ".join(filter(None, [degree_str, edu.institution]))
            right = " | ".join(filter(None, [edu.graduation_date, f"GPA: {edu.gpa}" if edu.gpa else ""]))
            _add_header_line(title, right)

    if clean.certifications:
        _add_section_heading("Certifications")
        for cert in clean.certifications:
            _add_bullet(" - ".join(filter(None, [cert.name, cert.issuer, cert.date])))

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
