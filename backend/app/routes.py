"""FastAPI 路由总览：

  POST   /api/sessions                  创建 session
  GET    /api/sessions/{id}             查 session（含消息）
  POST   /api/sessions/{id}/step        执行当前 step，SSE 流回
  POST   /api/sessions/{id}/edit        用户编辑当前 step 的结果，覆盖到 DB
  POST   /api/sessions/{id}/regenerate  重做当前 step（用于图片重生成）
  GET    /api/sessions/{id}/pdf         下载 PDF
  POST   /api/test/text                 测试文本 API 联通
  POST   /api/test/image                测试图片 API 联通
  GET    /static/<file>                 已生成的图片
"""
from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from . import repository as repo
from . import schemas as sc
from . import steps as step_runner
from .db import get_session as get_db_session
from .services import image as image_svc
from .services import llm as llm_svc
from .services import pdf as pdf_svc
from .services.provider_settings import resolve_image, resolve_text

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------

@router.post("/sessions", response_model=sc.SessionOut)
async def create_session(
    body: sc.CreateSessionRequest, db: AsyncSession = Depends(get_db_session)
) -> sc.SessionOut:
    if not body.theme.strip():
        raise HTTPException(400, "theme is required")
    s = await repo.create_session(
        db, theme=body.theme.strip(), settings=body.settings
    )
    # 写一条用户初始消息
    await repo.add_message(
        db,
        session_id=s.id,
        role="user",
        kind="theme",
        content=sc.MessageContent(text=body.theme.strip()),
    )
    s = await repo.get_session_by_id(db, s.id, with_messages=True)
    return s


@router.get("/sessions/{sid}", response_model=sc.SessionOut)
async def get_session(
    sid: UUID, db: AsyncSession = Depends(get_db_session)
) -> sc.SessionOut:
    try:
        return await repo.get_session_by_id(db, sid, with_messages=True)
    except LookupError:
        raise HTTPException(404, "session not found")


@router.post("/sessions/{sid}/step")
async def run_step(sid: UUID, db: AsyncSession = Depends(get_db_session)):
    """SSE 流：执行当前 step。前端用 EventSource 监听。"""
    try:
        await repo.get_session_by_id(db, sid)
    except LookupError:
        raise HTTPException(404, "session not found")

    async def event_stream() -> AsyncIterator[bytes]:
        try:
            async for ev in step_runner.run_step(db, sid):
                line = f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
                yield line.encode("utf-8")
        except Exception as e:
            err = {"type": "error", "message": f"{type(e).__name__}: {e}"}
            yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n".encode("utf-8")

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/sessions/{sid}/edit", response_model=sc.SessionOut)
async def edit_current_step(
    sid: UUID, body: sc.EditRequest, db: AsyncSession = Depends(get_db_session)
) -> sc.SessionOut:
    """编辑「已生成、未进入下一步」的结果。

    根据 session.current_step（指的是【下一个待执行】步骤）反推「刚生成的那步」是谁，
    把 body.data 用对应 schema 校验后覆盖回 DB。
    """
    try:
        s = await repo.get_session_by_id(db, sid)
    except LookupError:
        raise HTTPException(404, "session not found")

    # current_step = 「下一步要做的」。完成 story 后 current_step 已经是 characters。
    just_completed = _previous_step(s.current_step)
    if just_completed is None:
        raise HTTPException(400, f"无法编辑：当前状态 step={s.current_step}")

    try:
        if just_completed == "story":
            story = sc.Story.model_validate(body.data)
            await repo.update_session_state(db, sid, story=story)
            await repo.add_message(
                db,
                session_id=sid,
                role="user",
                kind="edit",
                content=sc.MessageContent(
                    text="✏️ 已编辑故事设定",
                    data=story.model_dump(by_alias=True),
                ),
            )
        elif just_completed == "characters":
            chars = [
                sc.Character.model_validate(c)
                for c in body.data.get("characters", body.data if isinstance(body.data, list) else [])
            ]
            await repo.update_session_state(db, sid, characters=chars)
            await repo.add_message(
                db,
                session_id=sid,
                role="user",
                kind="edit",
                content=sc.MessageContent(
                    text=f"✏️ 已编辑角色（共 {len(chars)} 个）",
                    data=[c.model_dump(by_alias=True) for c in chars],
                ),
            )
        elif just_completed in ("pages", "prompts", "images"):
            pages = [
                sc.Page.model_validate(p)
                for p in body.data.get("pages", body.data if isinstance(body.data, list) else [])
            ]
            await repo.update_session_state(db, sid, pages=pages)
            await repo.add_message(
                db,
                session_id=sid,
                role="user",
                kind="edit",
                content=sc.MessageContent(
                    text=f"✏️ 已编辑 {just_completed}（共 {len(pages)} 页）",
                    data=[p.model_dump(by_alias=True) for p in pages],
                ),
            )
        else:
            raise HTTPException(400, f"unknown step: {just_completed}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"invalid data: {e}")

    return await repo.get_session_by_id(db, sid, with_messages=True)


@router.post("/sessions/{sid}/regenerate")
async def regenerate_current_step(
    sid: UUID, db: AsyncSession = Depends(get_db_session)
):
    """重做上一步：把 current_step 退回到刚完成的那步，再走 /step。"""
    try:
        s = await repo.get_session_by_id(db, sid)
    except LookupError:
        raise HTTPException(404, "session not found")
    prev = _previous_step(s.current_step)
    if prev is None:
        raise HTTPException(400, f"no step to regenerate at step={s.current_step}")
    await repo.update_session_state(
        db,
        sid,
        current_step=prev,
        status="pending",
    )
    await repo.add_message(
        db,
        session_id=sid,
        role="user",
        kind="note",
        content=sc.MessageContent(text=f"🔄 请求重做：{prev}"),
    )
    return {"ok": True, "current_step": prev}


@router.get("/sessions/{sid}/pdf")
async def export_pdf(sid: UUID, db: AsyncSession = Depends(get_db_session)):
    try:
        s = await repo.get_session_by_id(db, sid)
    except LookupError:
        raise HTTPException(404, "session not found")
    if not s.story or not s.pages:
        raise HTTPException(400, "story 或 pages 未生成，无法导出 PDF")
    data = pdf_svc.build_pdf(s.story, s.pages)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="storybook-{sid}.pdf"'
        },
    )


# ---------------------------------------------------------------------------
# Test endpoints
# ---------------------------------------------------------------------------

class TestTextResponse(BaseModel):
    ok: bool
    message: str
    model: str | None = None
    base_url: str | None = None
    sample: str | None = None


@router.post("/test/text", response_model=TestTextResponse)
async def test_text(body: sc.TestRequest) -> TestTextResponse:
    overrides = body.settings.text if body.settings else None
    try:
        resolved = resolve_text(overrides)
    except ValueError as e:
        return TestTextResponse(ok=False, message=str(e))
    try:
        import time
        start = time.perf_counter()
        sample = await llm_svc.ping_text(resolved)
        elapsed = int((time.perf_counter() - start) * 1000)
        return TestTextResponse(
            ok=True,
            message=f"OK in {elapsed}ms",
            model=resolved.model,
            base_url=resolved.base_url or "(default)",
            sample=sample,
        )
    except Exception as e:
        return TestTextResponse(
            ok=False,
            message=f"{type(e).__name__}: {e}",
            model=resolved.model,
            base_url=resolved.base_url or "(default)",
        )


class TestImageResponse(BaseModel):
    ok: bool
    message: str
    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    url: str | None = None


@router.post("/test/image", response_model=TestImageResponse)
async def test_image(body: sc.TestRequest) -> TestImageResponse:
    image_overrides = body.settings.image if body.settings else None
    text_overrides = body.settings.text if body.settings else None
    try:
        text_fb = None
        try:
            text_fb = resolve_text(text_overrides)
        except ValueError:
            pass
        resolved = resolve_image(image_overrides, text_fb)
    except ValueError as e:
        return TestImageResponse(ok=False, message=str(e))
    try:
        import time
        start = time.perf_counter()
        url, _ = await image_svc.generate_image(
            "a single round red apple on plain white background, simple flat illustration",
            image_overrides,
            text_overrides,
        )
        elapsed = int((time.perf_counter() - start) * 1000)
        return TestImageResponse(
            ok=True,
            message=f"OK in {elapsed}ms",
            provider=resolved.provider,
            model=resolved.model,
            base_url=resolved.base_url or "(default)",
            url=url,
        )
    except Exception as e:
        return TestImageResponse(
            ok=False,
            message=f"{type(e).__name__}: {e}",
            provider=resolved.provider,
            model=resolved.model,
            base_url=resolved.base_url or "(default)",
        )


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _previous_step(current: sc.StepName) -> sc.StepName | None:
    """current_step 指向「下一个待执行」step，反推「刚完成」的是谁。"""
    seq: list[sc.StepName] = ["story", "characters", "pages", "prompts", "images", "done"]
    try:
        idx = seq.index(current)
    except ValueError:
        return None
    if idx == 0:
        return None  # 还没开始过任何步骤
    return seq[idx - 1]
