from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.db_models import TailoredVersionModel
from schemas.jd import JDAnalysis
from schemas.resume import ResumeSchema
from schemas.tailor import ATSScoreBreakdown, DiffCard
from schemas.version import TailoredVersionCreate, TailoredVersionOut, TailoredVersionSummary


def _to_out(row: TailoredVersionModel) -> TailoredVersionOut:
    return TailoredVersionOut(
        id=row.id,
        user_id=row.user_id,
        master_profile_id=row.master_profile_id,
        company_name=row.company_name,
        role_title=row.role_title,
        job_description=row.job_description,
        jd_analysis=JDAnalysis.model_validate(row.jd_analysis_json),
        before_score=row.before_score,
        after_score=row.after_score,
        before_score_breakdown=ATSScoreBreakdown.model_validate(row.before_score_json),
        after_score_breakdown=ATSScoreBreakdown.model_validate(row.after_score_json),
        tailored_resume=ResumeSchema.model_validate(row.tailored_resume_json),
        diff_cards=[DiffCard.model_validate(item) for item in row.diff_cards_json],
        llm_provider=row.llm_provider,
        llm_model=row.llm_model,
        embedding_provider=row.embedding_provider,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_summary(row: TailoredVersionModel) -> TailoredVersionSummary:
    return TailoredVersionSummary(
        id=row.id,
        company_name=row.company_name,
        role_title=row.role_title,
        before_score=row.before_score,
        after_score=row.after_score,
        llm_provider=row.llm_provider,
        llm_model=row.llm_model,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class VersionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_user(self, user_id: str, limit: int = 50) -> list[TailoredVersionSummary]:
        stmt = (
            select(TailoredVersionModel)
            .where(TailoredVersionModel.user_id == user_id)
            .order_by(TailoredVersionModel.updated_at.desc())
            .limit(limit)
        )
        rows = self.db.scalars(stmt).all()
        return [_to_summary(row) for row in rows]

    def get_by_id(self, version_id: str, user_id: str) -> TailoredVersionOut | None:
        stmt = select(TailoredVersionModel).where(
            TailoredVersionModel.id == version_id,
            TailoredVersionModel.user_id == user_id,
        )
        row = self.db.scalar(stmt)
        return _to_out(row) if row else None

    def create(self, user_id: str, payload: TailoredVersionCreate) -> TailoredVersionOut:
        row = TailoredVersionModel(
            user_id=user_id,
            master_profile_id=payload.master_profile_id,
            company_name=payload.company_name,
            role_title=payload.role_title,
            job_description=payload.job_description,
            jd_analysis_json=payload.jd_analysis.model_dump(),
            before_score=payload.before_score.overall_score,
            after_score=payload.after_score.overall_score,
            before_score_json=payload.before_score.model_dump(),
            after_score_json=payload.after_score.model_dump(),
            tailored_resume_json=payload.tailored_resume.model_dump(),
            diff_cards_json=[card.model_dump() for card in payload.diff_cards],
            llm_provider=payload.llm_provider,
            llm_model=payload.llm_model,
            embedding_provider=payload.embedding_provider,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return _to_out(row)

    def delete(self, version_id: str, user_id: str) -> bool:
        stmt = select(TailoredVersionModel).where(
            TailoredVersionModel.id == version_id,
            TailoredVersionModel.user_id == user_id,
        )
        row = self.db.scalar(stmt)
        if not row:
            return False
        self.db.delete(row)
        self.db.commit()
        return True
