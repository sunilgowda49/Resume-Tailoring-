from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from core.config import EmbeddingProviderName, Settings, get_settings
from core.exceptions import TailorCVError
from core.security import AuthUser, get_current_user
from routers.deps import get_active_llm_provider, get_embedding_override, get_gemini_key_override
from schemas.tailor import RescoreRequest, RescoreResponse, TailorRequest, TailorResponse
from services.llm_provider import LLMProvider
from services.tailor import rescore_live_edits, run_tailoring_pipeline

router = APIRouter(prefix="/api/tailor", tags=["tailor"])


@router.post("", response_model=TailorResponse)
async def tailor_resume(
    payload: TailorRequest,
    _user: AuthUser = Depends(get_current_user),
    llm_provider: LLMProvider = Depends(get_active_llm_provider),
    emb_override: EmbeddingProviderName | None = Depends(get_embedding_override),
    gemini_key_override: str | None = Depends(get_gemini_key_override),
    settings: Settings = Depends(get_settings),
) -> TailorResponse:
    return await run_tailoring_pipeline(
        resume=payload.resume,
        raw_resume_text=payload.raw_resume_text,
        job_description=payload.job_description,
        llm_provider=llm_provider,
        company_override=payload.company_name,
        role_override=payload.role_title,
        embedding_provider=payload.embedding_provider or emb_override,
        gemini_api_key_override=gemini_key_override,
        settings=settings,
    )


@router.post("/stream")
async def tailor_resume_stream(
    payload: TailorRequest,
    _user: AuthUser = Depends(get_current_user),
    llm_provider: LLMProvider = Depends(get_active_llm_provider),
    emb_override: EmbeddingProviderName | None = Depends(get_embedding_override),
    gemini_key_override: str | None = Depends(get_gemini_key_override),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Stream real-time Server-Sent Events (SSE) for each stage of the tailoring pipeline."""
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def _on_progress(step: dict[str, Any]) -> None:
        await queue.put({"event": "step", "data": step})

    async def _runner() -> None:
        try:
            result = await run_tailoring_pipeline(
                resume=payload.resume,
                raw_resume_text=payload.raw_resume_text,
                job_description=payload.job_description,
                llm_provider=llm_provider,
                company_override=payload.company_name,
                role_override=payload.role_title,
                embedding_provider=payload.embedding_provider or emb_override,
                gemini_api_key_override=gemini_key_override,
                settings=settings,
                on_progress=_on_progress,
            )
            await queue.put({"event": "result", "data": result.model_dump(mode="json")})
        except TailorCVError as exc:
            await queue.put(
                {
                    "event": "error",
                    "data": {"code": exc.code, "message": exc.message, "status_code": exc.status_code},
                }
            )
        except Exception as exc:
            await queue.put(
                {
                    "event": "error",
                    "data": {"code": "internal_error", "message": str(exc), "status_code": 500},
                }
            )
        finally:
            await queue.put(None)

    async def _event_generator() -> AsyncGenerator[str, None]:
        task = asyncio.create_task(_runner())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                event_name = item["event"]
                payload_json = json.dumps(item["data"], default=str)
                yield f"event: {event_name}\ndata: {payload_json}\n\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/rescore", response_model=RescoreResponse)
async def rescore_tailored_resume(
    payload: RescoreRequest,
    _user: AuthUser = Depends(get_current_user),
    emb_override: EmbeddingProviderName | None = Depends(get_embedding_override),
    gemini_key_override: str | None = Depends(get_gemini_key_override),
    settings: Settings = Depends(get_settings),
) -> RescoreResponse:
    return await rescore_live_edits(
        original_resume=payload.original_resume,
        raw_resume_text=payload.raw_resume_text,
        jd_analysis=payload.jd_analysis,
        job_description=payload.job_description,
        selected_resume=payload.selected_resume,
        diff_cards=payload.diff_cards,
        embedding_provider=payload.embedding_provider or emb_override,
        gemini_api_key_override=gemini_key_override,
        settings=settings,
    )
