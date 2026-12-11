from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from core.exceptions import ResourceNotFoundError
from core.security import AuthUser, get_current_user
from database import get_db
from repositories.version_repo import VersionRepository
from schemas.version import TailoredVersionCreate, TailoredVersionOut, TailoredVersionSummary

router = APIRouter(prefix="/api/versions", tags=["versions"])


@router.get("", response_model=list[TailoredVersionSummary])
def list_versions(
    limit: int = Query(default=50, ge=1, le=200),
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TailoredVersionSummary]:
    return VersionRepository(db).list_for_user(user.id, limit=limit)


@router.get("/{version_id}", response_model=TailoredVersionOut)
def get_version(
    version_id: str,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredVersionOut:
    version = VersionRepository(db).get_by_id(version_id, user.id)
    if not version:
        raise ResourceNotFoundError("Tailored version not found.")
    return version


@router.post("", response_model=TailoredVersionOut, status_code=status.HTTP_201_CREATED)
def save_version(
    payload: TailoredVersionCreate,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TailoredVersionOut:
    return VersionRepository(db).create(user.id, payload)


@router.delete("/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_version(
    version_id: str,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    deleted = VersionRepository(db).delete(version_id, user.id)
    if not deleted:
        raise ResourceNotFoundError("Tailored version not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
