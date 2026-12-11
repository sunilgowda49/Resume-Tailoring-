from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Response

from core.security import AuthUser, get_current_user
from schemas.settings import ExportRequest
from services.exporter import export_docx, export_pdf

router = APIRouter(prefix="/api/exports", tags=["exports"])


def _safe_filename(prefix: str | None, fallback: str) -> str:
    base = (prefix or fallback or "TailorCV_Resume").strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("_")
    return cleaned or "TailorCV_Resume"


@router.post("")
def download_resume_export(
    payload: ExportRequest,
    _user: AuthUser = Depends(get_current_user),
) -> Response:
    stem = _safe_filename(payload.filename_prefix, payload.resume.contact.full_name or "TailorCV_Resume")

    if payload.format == "docx":
        data = export_docx(payload.resume)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{stem}.docx"',
                "X-Export-Engine": "python-docx",
            },
        )

    pdf_bytes, used_engine = export_pdf(payload.resume, engine=payload.engine)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{stem}.pdf"',
            "X-Export-Engine": used_engine,
            "Access-Control-Expose-Headers": "X-Export-Engine, Content-Disposition",
        },
    )
