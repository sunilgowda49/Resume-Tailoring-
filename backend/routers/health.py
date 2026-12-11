from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from core.config import Settings, get_settings
from database import get_db
from services.exporter import is_typst_cli_available, is_weasyprint_available

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("")
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "app": settings.app_name,
        "database": "sqlite" if settings.is_sqlite else "postgresql",
        "default_provider": settings.llm_provider,
        "default_embedding_provider": settings.embedding_provider,
        "typst_available": is_typst_cli_available(),
        "weasyprint_available": is_weasyprint_available(),
        "supabase_auth_enabled": settings.supabase_auth_enabled,
    }
