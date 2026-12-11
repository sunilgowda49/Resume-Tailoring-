from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from core.config import Settings, get_settings
from core.exceptions import ResumeParseError
from core.security import AuthUser, get_current_user
from database import get_db
from repositories.profile_repo import ProfileRepository
from routers.deps import get_active_llm_provider
from schemas.profile import MasterProfileCreate
from schemas.resume import ParsedResumeResponse
from services.llm_provider import LLMProvider
from services.parser import parse_resume_file

router = APIRouter(prefix="/api/resumes", tags=["resumes"])


@router.post("/parse", response_model=ParsedResumeResponse)
async def upload_and_parse_resume(
    file: UploadFile = File(...),
    save_as_master: bool = Form(default=True),
    profile_title: str | None = Form(default=None),
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    llm_provider: LLMProvider = Depends(get_active_llm_provider),
    settings: Settings = Depends(get_settings),
) -> ParsedResumeResponse:
    filename = file.filename or "resume.pdf"
    content = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if not content:
        raise ResumeParseError("Uploaded file is empty.")
    if len(content) > max_bytes:
        raise ResumeParseError(
            f"Uploaded file exceeds the {settings.max_upload_size_mb} MB limit."
        )

    parsed, file_type = await parse_resume_file(filename, content, llm_provider)

    if save_as_master:
        repo = ProfileRepository(db)
        title = (
            (profile_title or "").strip()
            or (f"{parsed.resume.contact.full_name} — Master Profile" if parsed.resume.contact.full_name else filename)
        )
        saved = repo.create(
            user.id,
            MasterProfileCreate(
                title=title,
                source_filename=filename,
                file_type=file_type,
                raw_text=parsed.raw_text,
                parsed_json=parsed.resume,
                is_default=True,
            ),
        )
        parsed.profile_id = saved.id

    return parsed
