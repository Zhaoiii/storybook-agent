"""Pipeline 步骤编排 —— 每一步是一个 async 生成器，yield SSE 事件字典。

事件协议（每个 event 是 dict，前端 JSON 序列化）：
  {"type": "start", "step": "story"}
  {"type": "token", "text": "..."}             # 流式字符（仅文本步骤）
  {"type": "log",   "text": "..."}             # 调试/进度日志
  {"type": "data",  "key": "story", "value": {...}}  # 部分结果（增量）
  {"type": "done",  "step": "story", "next": "characters", "result": {...}}
  {"type": "error", "message": "...", "raw": "..."}

步骤完成后：
- 把结果写入 sessions 表
- 写一条 assistant message 进 messages 表
- 设 current_step = 下一步、status = awaiting_review
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, AsyncIterator
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from . import repository as repo
from . import schemas as sc
from .services import image as image_svc
from .services import llm as llm_svc
from .services import prompt_builder
from .services import prompts as p_tpl
from .services.provider_settings import resolve_image, resolve_text

logger = logging.getLogger(__name__)


# 步骤顺序 + 各自的「下一步」
STEPS: list[sc.StepName] = ["story", "characters", "pages", "prompts", "images"]
NEXT_OF: dict[sc.StepName, sc.StepName] = {
    "story": "characters",
    "characters": "pages",
    "pages": "prompts",
    "prompts": "images",
    "images": "done",
}


async def run_step(
    db: AsyncSession,
    session_id: UUID,
) -> AsyncIterator[dict[str, Any]]:
    """根据 session.current_step 跑对应步骤。"""
    s = await repo.get_session_by_id(db, session_id)
    step = s.current_step

    yield {"type": "start", "step": step}

    await repo.update_session_state(db, session_id, status="running", last_error=None)

    try:
        if step == "story":
            async for ev in _run_story(db, s):
                yield ev
        elif step == "characters":
            async for ev in _run_characters(db, s):
                yield ev
        elif step == "pages":
            async for ev in _run_pages(db, s):
                yield ev
        elif step == "prompts":
            async for ev in _run_prompts(db, s):
                yield ev
        elif step == "images":
            async for ev in _run_images(db, s):
                yield ev
        elif step == "done":
            yield {"type": "log", "text": "已完成"}
            return
    except Exception as e:
        msg = f"{type(e).__name__}: {e}"
        logger.exception("step %s failed: %s", step, msg)
        await repo.update_session_state(
            db, session_id, status="error", last_error=msg
        )
        await repo.add_message(
            db,
            session_id=session_id,
            role="assistant",
            kind="error",
            content=sc.MessageContent(text=f"❌ 步骤 {step} 失败：{msg}"),
        )
        yield {"type": "error", "message": msg}
        return

    next_step = NEXT_OF[step]
    await repo.update_session_state(
        db,
        session_id,
        current_step=next_step,
        status="awaiting_review" if next_step != "done" else "done",
    )
    yield {"type": "done", "step": step, "next": next_step}


# ---------------------------------------------------------------------------
# Step 1: story
# ---------------------------------------------------------------------------

async def _run_story(
    db: AsyncSession, s: sc.SessionOut
) -> AsyncIterator[dict[str, Any]]:
    text_settings = resolve_text(s.settings.text)
    # 把 token 放到队列里异步消费，并实时 yield 出去
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def _do_call() -> sc.Story:
        story, _raw = await llm_svc.call_structured(
            text_settings,
            sc.Story,
            system=p_tpl.STORY_SYSTEM_PROMPT,
            user=p_tpl.build_story_user_prompt(s.theme),
            temperature=0.9,
            max_tokens=1500,
            on_token=lambda t: queue.put_nowait(t),
        )
        await queue.put(None)  # 哨兵：流结束
        return story

    task = asyncio.create_task(_do_call())
    try:
        while True:
            piece = await queue.get()
            if piece is None:
                break
            yield {"type": "token", "text": piece}
        story = await task
    except Exception:
        if not task.done():
            task.cancel()
        raise

    await repo.update_session_state(db, s.id, story=story)
    await repo.add_message(
        db,
        session_id=s.id,
        role="assistant",
        kind="story",
        content=sc.MessageContent(
            text=f"📖 故事设定生成完成：《{story.title}》",
            data=story.model_dump(by_alias=True),
        ),
    )
    yield {"type": "data", "key": "story", "value": story.model_dump(by_alias=True)}


# ---------------------------------------------------------------------------
# Step 2: characters
# ---------------------------------------------------------------------------

async def _run_characters(
    db: AsyncSession, s: sc.SessionOut
) -> AsyncIterator[dict[str, Any]]:
    if s.story is None:
        raise RuntimeError("故事尚未生成，无法生成角色")
    text_settings = resolve_text(s.settings.text)

    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def _do_call() -> sc.CharactersBundle:
        bundle, _raw = await llm_svc.call_structured(
            text_settings,
            sc.CharactersBundle,
            system=p_tpl.CHARACTER_SYSTEM_PROMPT,
            user=p_tpl.build_character_user_prompt(s.story),  # type: ignore[arg-type]
            temperature=0.6,
            max_tokens=4096,
            on_token=lambda t: queue.put_nowait(t),
        )
        await queue.put(None)
        return bundle

    task = asyncio.create_task(_do_call())
    try:
        while True:
            piece = await queue.get()
            if piece is None:
                break
            yield {"type": "token", "text": piece}
        bundle = await task
    except Exception:
        if not task.done():
            task.cancel()
        raise

    chars = bundle.characters
    await repo.update_session_state(db, s.id, characters=chars)
    await repo.add_message(
        db,
        session_id=s.id,
        role="assistant",
        kind="characters",
        content=sc.MessageContent(
            text=f"🎭 角色设计完成：{len(chars)} 个角色",
            data=[c.model_dump(by_alias=True) for c in chars],
        ),
    )
    yield {
        "type": "data",
        "key": "characters",
        "value": [c.model_dump(by_alias=True) for c in chars],
    }


# ---------------------------------------------------------------------------
# Step 3: pages —— 每页单独一次 LLM 调用，单页失败重试，二次失败用占位
# ---------------------------------------------------------------------------

async def _run_pages(
    db: AsyncSession, s: sc.SessionOut
) -> AsyncIterator[dict[str, Any]]:
    if s.story is None or s.characters is None:
        raise RuntimeError("故事或角色缺失，无法生成分页")
    text_settings = resolve_text(s.settings.text)
    known_ids = {c.id for c in s.characters}
    total = s.story.total_pages

    pages: list[sc.Page] = []
    errors: list[str] = []

    for i in range(1, total + 1):
        yield {"type": "log", "text": f"⏳ 生成第 {i}/{total} 页 …"}
        prev_narrations = [p.narration for p in pages if p.narration]

        try:
            page = await _generate_single_page(
                text_settings,
                story=s.story,
                characters=s.characters,
                page_number=i,
                previous_narrations=prev_narrations,
                known_ids=known_ids,
            )
        except Exception as e:
            reason = f"{type(e).__name__}: {e}"
            errors.append(f"page {i}: {reason}")
            page = sc.Page(
                pageNumber=i,
                narration=f"（第 {i} 页生成失败：{reason[:80]}）",
            )
            yield {"type": "log", "text": f"⚠ page {i}: {reason[:200]}"}

        pages.append(page)
        # 实时把这页结果 push 给前端
        yield {
            "type": "data",
            "key": "page",
            "value": page.model_dump(by_alias=True),
            "index": i,
        }

    await repo.update_session_state(db, s.id, pages=pages)

    summary = f"📄 分页完成：{len(pages) - len(errors)}/{total} 页成功"
    text_summary = summary + ("\n" + "\n".join(errors) if errors else "")
    await repo.add_message(
        db,
        session_id=s.id,
        role="assistant",
        kind="pages",
        content=sc.MessageContent(
            text=text_summary,
            data=[p.model_dump(by_alias=True) for p in pages],
        ),
    )
    yield {
        "type": "data",
        "key": "pages",
        "value": [p.model_dump(by_alias=True) for p in pages],
    }


async def _generate_single_page(
    text_settings,
    *,
    story: sc.Story,
    characters: list[sc.Character],
    page_number: int,
    previous_narrations: list[str],
    known_ids: set[str],
) -> sc.Page:
    """两轮重试。"""
    last_err: Exception | None = None
    for attempt in (1, 2):
        try:
            page, _raw = await llm_svc.call_structured(
                text_settings,
                sc.Page,
                system=p_tpl.SINGLE_PAGE_SYSTEM_PROMPT
                + ("\n\n【重试提醒】上次失败，请严格输出 JSON。" if attempt > 1 else ""),
                user=p_tpl.build_single_page_user_prompt(
                    story=story,
                    characters=characters,
                    page_number=page_number,
                    previous_narrations=previous_narrations,
                ),
                temperature=0.5 if attempt > 1 else 0.75,
                max_tokens=1200,
                max_attempts=2,
            )
            # sanitize: page_number 强制；characters 必须是已知 id
            page.page_number = page_number
            page.scene.characters = [c for c in page.scene.characters if c in known_ids]
            return page
        except Exception as e:
            last_err = e
            continue
    assert last_err is not None
    raise last_err


# ---------------------------------------------------------------------------
# Step 4: prompts —— 纯函数，无 LLM
# ---------------------------------------------------------------------------

async def _run_prompts(
    db: AsyncSession, s: sc.SessionOut
) -> AsyncIterator[dict[str, Any]]:
    if s.story is None or s.characters is None or s.pages is None:
        raise RuntimeError("故事/角色/分页缺失，无法构建图片 Prompt")

    new_pages = []
    for p in s.pages:
        prompt = prompt_builder.build_image_prompt(
            story=s.story, characters=s.characters, page=p
        )
        np = p.model_copy(update={"image_prompt": prompt})
        new_pages.append(np)
        yield {
            "type": "data",
            "key": "page",
            "value": np.model_dump(by_alias=True),
            "index": p.page_number,
        }
        # 让前端能逐条看到，避免一次刷新整 8 页
        await asyncio.sleep(0)

    await repo.update_session_state(db, s.id, pages=new_pages)
    await repo.add_message(
        db,
        session_id=s.id,
        role="assistant",
        kind="prompts",
        content=sc.MessageContent(
            text=f"🪄 已为 {len(new_pages)} 页生成图片 Prompt",
            data=[p.model_dump(by_alias=True) for p in new_pages],
        ),
    )
    yield {
        "type": "data",
        "key": "pages",
        "value": [p.model_dump(by_alias=True) for p in new_pages],
    }


# ---------------------------------------------------------------------------
# Step 5: images
# ---------------------------------------------------------------------------

async def _run_images(
    db: AsyncSession, s: sc.SessionOut
) -> AsyncIterator[dict[str, Any]]:
    if s.pages is None:
        raise RuntimeError("分页缺失，无法生成图片")
    # 验证图片 provider 可用（缺 key 等 → 提前抛）
    _ = resolve_image(s.settings.image, None)

    total = len(s.pages)
    new_pages: list[sc.Page] = []
    errors: list[str] = []

    for p in s.pages:
        if not p.image_prompt:
            new_pages.append(p)
            yield {"type": "log", "text": f"⏭️ page {p.page_number}：无 prompt，跳过"}
            continue

        yield {"type": "log", "text": f"🎨 生成 page {p.page_number} 的图片 …"}
        try:
            url, _resolved = await image_svc.generate_image(
                p.image_prompt, s.settings.image, s.settings.text
            )
            np = p.model_copy(update={"image_url": url})
        except Exception as e:
            reason = f"{type(e).__name__}: {e}"
            errors.append(f"page {p.page_number}: {reason}")
            np = p.model_copy(update={"image_url": None})
            yield {"type": "log", "text": f"⚠ page {p.page_number}: {reason[:200]}"}

        new_pages.append(np)
        yield {
            "type": "data",
            "key": "page",
            "value": np.model_dump(by_alias=True),
            "index": np.page_number,
        }

    await repo.update_session_state(db, s.id, pages=new_pages)

    ok = sum(1 for p in new_pages if p.image_url)
    summary = f"🖼️ 图片生成完成：{ok}/{total} 成功"
    text_summary = summary + ("\n" + "\n".join(errors) if errors else "")
    await repo.add_message(
        db,
        session_id=s.id,
        role="assistant",
        kind="images",
        content=sc.MessageContent(
            text=text_summary,
            data=[p.model_dump(by_alias=True) for p in new_pages],
        ),
    )
    yield {
        "type": "data",
        "key": "pages",
        "value": [p.model_dump(by_alias=True) for p in new_pages],
    }
