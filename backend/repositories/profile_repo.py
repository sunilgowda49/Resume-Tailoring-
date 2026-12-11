from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from models.db_models import MasterProfileModel
from schemas.profile import MasterProfileCreate, MasterProfileOut, MasterProfileUpdate
from schemas.resume import ResumeSchema


def _to_out(row: MasterProfileModel) -> MasterProfileOut:
    return MasterProfileOut(
        id=row.id,
        user_id=row.user_id,
        title=row.title,
        source_filename=row.source_filename,
        file_type=row.file_type,
        raw_text=row.raw_text,
        parsed_json=ResumeSchema.model_validate(row.parsed_json),
        is_default=row.is_default,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class ProfileRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_user(self, user_id: str) -> list[MasterProfileOut]:
        stmt = (
            select(MasterProfileModel)
            .where(MasterProfileModel.user_id == user_id)
            .order_by(MasterProfileModel.is_default.desc(), MasterProfileModel.updated_at.desc())
        )
        rows = self.db.scalars(stmt).all()
        return [_to_out(row) for row in rows]

    def get_by_id(self, profile_id: str, user_id: str) -> MasterProfileOut | None:
        stmt = select(MasterProfileModel).where(
            MasterProfileModel.id == profile_id,
            MasterProfileModel.user_id == user_id,
        )
        row = self.db.scalar(stmt)
        return _to_out(row) if row else None

    def get_default(self, user_id: str) -> MasterProfileOut | None:
        stmt = (
            select(MasterProfileModel)
            .where(MasterProfileModel.user_id == user_id)
            .order_by(MasterProfileModel.is_default.desc(), MasterProfileModel.updated_at.desc())
        )
        row = self.db.scalar(stmt)
        return _to_out(row) if row else None

    def create(self, user_id: str, payload: MasterProfileCreate) -> MasterProfileOut:
        if payload.is_default:
            self.db.execute(
                update(MasterProfileModel)
                .where(MasterProfileModel.user_id == user_id)
                .values(is_default=False)
            )
        row = MasterProfileModel(
            user_id=user_id,
            title=payload.title,
            source_filename=payload.source_filename,
            file_type=payload.file_type,
            raw_text=payload.raw_text,
            parsed_json=payload.parsed_json.model_dump(),
            is_default=payload.is_default,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return _to_out(row)

    def update(self, profile_id: str, user_id: str, payload: MasterProfileUpdate) -> MasterProfileOut | None:
        stmt = select(MasterProfileModel).where(
            MasterProfileModel.id == profile_id,
            MasterProfileModel.user_id == user_id,
        )
        row = self.db.scalar(stmt)
        if not row:
            return None

        if payload.is_default is True:
            self.db.execute(
                update(MasterProfileModel)
                .where(MasterProfileModel.user_id == user_id, MasterProfileModel.id != profile_id)
                .values(is_default=False)
            )

        if payload.title is not None:
            row.title = payload.title
        if payload.parsed_json is not None:
            row.parsed_json = payload.parsed_json.model_dump()
        if payload.raw_text is not None:
            row.raw_text = payload.raw_text
        if payload.is_default is not None:
            row.is_default = payload.is_default

        self.db.commit()
        self.db.refresh(row)
        return _to_out(row)

    def delete(self, profile_id: str, user_id: str) -> bool:
        stmt = select(MasterProfileModel).where(
            MasterProfileModel.id == profile_id,
            MasterProfileModel.user_id == user_id,
        )
        row = self.db.scalar(stmt)
        if not row:
            return False
        self.db.delete(row)
        self.db.commit()
        return True
