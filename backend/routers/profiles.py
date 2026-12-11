from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from core.exceptions import ResourceNotFoundError
from core.security import AuthUser, get_current_user
from database import get_db
from repositories.profile_repo import ProfileRepository
from schemas.profile import MasterProfileCreate, MasterProfileOut, MasterProfileUpdate
from services.parser import ensure_resume_ids

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


@router.get("", response_model=list[MasterProfileOut])
def list_profiles(
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MasterProfileOut]:
    return ProfileRepository(db).list_for_user(user.id)


@router.get("/default", response_model=MasterProfileOut | None)
def get_default_profile(
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterProfileOut | None:
    return ProfileRepository(db).get_default(user.id)


@router.get("/{profile_id}", response_model=MasterProfileOut)
def get_profile(
    profile_id: str,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterProfileOut:
    profile = ProfileRepository(db).get_by_id(profile_id, user.id)
    if not profile:
        raise ResourceNotFoundError("Master profile not found.")
    return profile


@router.post("", response_model=MasterProfileOut, status_code=status.HTTP_201_CREATED)
def create_profile(
    payload: MasterProfileCreate,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterProfileOut:
    payload.parsed_json = ensure_resume_ids(payload.parsed_json)
    return ProfileRepository(db).create(user.id, payload)


@router.put("/{profile_id}", response_model=MasterProfileOut)
def update_profile(
    profile_id: str,
    payload: MasterProfileUpdate,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MasterProfileOut:
    if payload.parsed_json is not None:
        payload.parsed_json = ensure_resume_ids(payload.parsed_json)
    updated = ProfileRepository(db).update(profile_id, user.id, payload)
    if not updated:
        raise ResourceNotFoundError("Master profile not found.")
    return updated


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(
    profile_id: str,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    deleted = ProfileRepository(db).delete(profile_id, user.id)
    if not deleted:
        raise ResourceNotFoundError("Master profile not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
