from __future__ import annotations

import copy
import re
import unicodedata

from schemas.resume import ResumeSchema

_UNICODE_REPLACEMENTS: dict[str, str] = {
    "\u2010": "-",  # hyphen
    "\u2011": "-",  # non-breaking hyphen
    "\u2012": "-",  # figure dash
    "\u2013": "-",  # en dash
    "\u2014": "-",  # em dash
    "\u2015": "-",  # horizontal bar
    "\u2212": "-",  # minus sign
    "\ufe63": "-",  # small hyphen-minus
    "\uff0d": "-",  # fullwidth hyphen-minus
    "\u2018": "'",  # left single quote
    "\u2019": "'",  # right single quote
    "\u201a": "'",
    "\u201b": "'",
    "\u2032": "'",
    "\u201c": '"',  # left double quote
    "\u201d": '"',  # right double quote
    "\u201e": '"',
    "\u201f": '"',
    "\u2033": '"',
    "\u2026": "...",  # ellipsis
    "\u00a0": " ",  # non-breaking space
    "\u2000": " ",
    "\u2001": " ",
    "\u2002": " ",
    "\u2003": " ",
    "\u2004": " ",
    "\u2005": " ",
    "\u2006": " ",
    "\u2007": " ",
    "\u2008": " ",
    "\u2009": " ",
    "\u200a": " ",
    "\u202f": " ",
    "\u205f": " ",
    "\u3000": " ",
    "\u200b": "",   # zero-width space
    "\u200c": "",
    "\u200d": "",
    "\ufeff": "",
    "\u00ad": "",   # soft hyphen
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\u2192": "->",
    "\u2794": "->",
    "\u27a1": "->",
    "\u2022": "-",  # bullet
    "\u25aa": "-",  # black small square
    "\u25ab": "-",
    "\u25cf": "-",  # black circle
    "\u25cb": "-",
    "\u25a0": "-",  # black square
    "\u25a1": "-",
    "\u2713": "-",
    "\u2714": "-",
    "\u2756": "-",
    "\u27a2": "-",
}

_TRANS_TABLE = str.maketrans(_UNICODE_REPLACEMENTS)


def sanitize_ascii_text(text: str, *, preserve_newlines: bool = False) -> str:
    """
    Convert any Unicode punctuation, non-breaking hyphens, em/en-dashes, ligatures,
    or stray symbols into clean standard ASCII so PDF exports never show missing-glyph boxes.
    """
    if not text:
        return ""
    replaced = text.translate(_TRANS_TABLE)
    normalized = unicodedata.normalize("NFKD", replaced)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    if preserve_newlines:
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in ascii_only.splitlines()]
        return "\n".join(line for line in lines if line)
    return re.sub(r"[ \t]+", " ", ascii_only).strip()


def sanitize_resume_ascii(resume: ResumeSchema) -> ResumeSchema:
    """Return a deep copy of `resume` with all fields normalized to clean ASCII punctuation."""
    clean = copy.deepcopy(resume)

    clean.contact.full_name = sanitize_ascii_text(clean.contact.full_name)
    clean.contact.email = sanitize_ascii_text(clean.contact.email)
    clean.contact.phone = sanitize_ascii_text(clean.contact.phone)
    clean.contact.location = sanitize_ascii_text(clean.contact.location)
    clean.contact.linkedin = sanitize_ascii_text(clean.contact.linkedin)
    clean.contact.github = sanitize_ascii_text(clean.contact.github)
    clean.contact.portfolio = sanitize_ascii_text(clean.contact.portfolio)
    clean.contact.other_links = [
        v for v in (sanitize_ascii_text(x) for x in clean.contact.other_links) if v
    ]

    clean.summary = sanitize_ascii_text(clean.summary)

    for cat in clean.skills:
        cat.category = sanitize_ascii_text(cat.category) or "Technical Skills"
        cat.items = [v for v in (sanitize_ascii_text(item) for item in cat.items) if v]

    for exp in clean.experience:
        exp.company = sanitize_ascii_text(exp.company)
        exp.role = sanitize_ascii_text(exp.role)
        exp.location = sanitize_ascii_text(exp.location)
        exp.start_date = sanitize_ascii_text(exp.start_date)
        exp.end_date = sanitize_ascii_text(exp.end_date)
        exp.bullets = [
            v.lstrip("- ").strip() if v.startswith("- ") else v
            for v in (sanitize_ascii_text(b) for b in exp.bullets)
            if v
        ]

    for proj in clean.projects:
        proj.name = sanitize_ascii_text(proj.name)
        proj.role_or_tech = sanitize_ascii_text(proj.role_or_tech)
        proj.tech_stack = [v for v in (sanitize_ascii_text(t) for t in proj.tech_stack) if v]
        proj.url = sanitize_ascii_text(proj.url)
        proj.start_date = sanitize_ascii_text(proj.start_date)
        proj.end_date = sanitize_ascii_text(proj.end_date)
        proj.bullets = [
            v.lstrip("- ").strip() if v.startswith("- ") else v
            for v in (sanitize_ascii_text(b) for b in proj.bullets)
            if v
        ]

    for edu in clean.education:
        edu.institution = sanitize_ascii_text(edu.institution)
        edu.degree = sanitize_ascii_text(edu.degree)
        edu.field_of_study = sanitize_ascii_text(edu.field_of_study)
        edu.location = sanitize_ascii_text(edu.location)
        edu.graduation_date = sanitize_ascii_text(edu.graduation_date)
        edu.gpa = sanitize_ascii_text(edu.gpa)
        edu.honors = [v for v in (sanitize_ascii_text(h) for h in edu.honors) if v]

    for cert in clean.certifications:
        cert.name = sanitize_ascii_text(cert.name)
        cert.issuer = sanitize_ascii_text(cert.issuer)
        cert.date = sanitize_ascii_text(cert.date)
        cert.credential_id = sanitize_ascii_text(cert.credential_id)

    return clean
