"""Session / message 读写 —— 直接走 SQL 把 sessions / messages 表当文档存。

不用 ORM 模型类，因为：
- 字段大多是 JSONB
- 演化频繁，写 Mapped 字段维护成本高
- 上层全部用 Pydantic schema，已经能保证类型安全
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from . import schemas as sc

# 哨兵：update_session_state 的 column 参数传 _UNSET 表示「不动这个字段」
class _Sentinel:
    def __repr__(self) -> str:
        return "<UNSET>"

UNSET: Any = _Sentinel()


# ---------------------------------------------------------------------------
# 内部 helper
# ---------------------------------------------------------------------------

def _to_jsonb(obj: Any) -> str:
    if obj is None:
        return "null"
    if isinstance(obj, sc.BaseModel):
        return obj.model_dump_json(by_alias=True)
    return json.dumps(obj, ensure_ascii=False, default=_default)


def _default(o: Any):
    if isinstance(o, UUID):
        return str(o)
    if isinstance(o, datetime):
        return o.isoformat()
    if isinstance(o, sc.BaseModel):
        return o.model_dump(by_alias=True)
    raise TypeError(f"Object of type {type(o).__name__} not JSON serializable")


def _row_to_session(row: dict[str, Any]) -> sc.SessionOut:
    settings = row.get("settings") or {}
    return sc.SessionOut(
        id=row["id"],
        theme=row["theme"],
        current_step=row["current_step"],
        status=row["status"],
        settings=sc.ProviderSettings.model_validate(settings),
        story=sc.Story.model_validate(row["story"]) if row.get("story") else None,
        characters=(
            [sc.Character.model_validate(c) for c in row["characters"]]
            if row.get("characters")
            else None
        ),
        pages=(
            [sc.Page.model_validate(p) for p in row["pages"]]
            if row.get("pages")
            else None
        ),
        last_error=row.get("last_error"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        messages=[],
    )


def _row_to_message(row: dict[str, Any]) -> sc.MessageOut:
    return sc.MessageOut(
        id=row["id"],
        session_id=row["session_id"],
        role=row["role"],
        kind=row["kind"],
        content=sc.MessageContent.model_validate(row["content"]),
        created_at=row["created_at"],
    )


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------

async def create_session(
    db: AsyncSession,
    *,
    theme: str,
    settings: sc.ProviderSettings | None,
) -> sc.SessionOut:
    sid = sc.new_uuid()
    settings_obj = settings or sc.ProviderSettings()
    await db.execute(
        text(
            """
            INSERT INTO sessions (id, theme, current_step, status, settings)
            VALUES (:id, :theme, 'story', 'pending', CAST(:settings AS JSONB))
            """
        ),
        {
            "id": sid,
            "theme": theme,
            "settings": _to_jsonb(settings_obj),
        },
    )
    await db.commit()
    return await get_session_by_id(db, sid)


async def get_session_by_id(
    db: AsyncSession, sid: UUID, *, with_messages: bool = False
) -> sc.SessionOut:
    row = (
        await db.execute(
            text("SELECT * FROM sessions WHERE id = :id"),
            {"id": sid},
        )
    ).mappings().one_or_none()
    if row is None:
        raise LookupError(f"session not found: {sid}")
    s = _row_to_session(dict(row))
    if with_messages:
        s.messages = await list_messages(db, sid)
    return s


async def list_messages(db: AsyncSession, sid: UUID) -> list[sc.MessageOut]:
    rows = (
        await db.execute(
            text(
                "SELECT * FROM messages WHERE session_id = :sid ORDER BY created_at ASC, id ASC"
            ),
            {"sid": sid},
        )
    ).mappings().all()
    return [_row_to_message(dict(r)) for r in rows]


async def update_session_state(
    db: AsyncSession,
    sid: UUID,
    *,
    current_step: str | None = None,
    status: str | None = None,
    story: Any = UNSET,
    characters: Any = UNSET,
    pages: Any = UNSET,
    last_error: Any = UNSET,
    settings: Any = UNSET,
) -> None:
    """局部更新 sessions 行 —— 任意字段传 UNSET 表示不动；传 None 表示置 null。"""
    sets: list[str] = ["updated_at = now()"]
    params: dict[str, Any] = {"id": sid}

    if current_step is not None:
        sets.append("current_step = :current_step")
        params["current_step"] = current_step
    if status is not None:
        sets.append("status = :status")
        params["status"] = status
    if story is not UNSET:
        sets.append("story = CAST(:story AS JSONB)")
        params["story"] = _to_jsonb(story)
    if characters is not UNSET:
        sets.append("characters = CAST(:characters AS JSONB)")
        params["characters"] = (
            _to_jsonb([c.model_dump(by_alias=True) for c in characters])
            if characters is not None
            else "null"
        )
    if pages is not UNSET:
        sets.append("pages = CAST(:pages AS JSONB)")
        params["pages"] = (
            _to_jsonb([p.model_dump(by_alias=True) for p in pages])
            if pages is not None
            else "null"
        )
    if last_error is not UNSET:
        sets.append("last_error = :last_error")
        params["last_error"] = last_error
    if settings is not UNSET:
        sets.append("settings = CAST(:settings AS JSONB)")
        params["settings"] = _to_jsonb(settings)

    if len(sets) == 1:
        return
    sql = f"UPDATE sessions SET {', '.join(sets)} WHERE id = :id"
    await db.execute(text(sql), params)
    await db.commit()


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------

async def add_message(
    db: AsyncSession,
    *,
    session_id: UUID,
    role: sc.MessageRole,
    kind: sc.MessageKind,
    content: sc.MessageContent,
) -> sc.MessageOut:
    mid = sc.new_uuid()
    await db.execute(
        text(
            """
            INSERT INTO messages (id, session_id, role, kind, content)
            VALUES (:id, :sid, :role, :kind, CAST(:content AS JSONB))
            """
        ),
        {
            "id": mid,
            "sid": session_id,
            "role": role,
            "kind": kind,
            "content": _to_jsonb(content),
        },
    )
    await db.commit()
    row = (
        await db.execute(text("SELECT * FROM messages WHERE id = :id"), {"id": mid})
    ).mappings().one()
    return _row_to_message(dict(row))
