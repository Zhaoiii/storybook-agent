"""SQLAlchemy 2.x async engine + session factory + table DDL.

Two tables only:
- sessions: 一次绘本生成的全部状态 (settings, theme, story, characters, pages, current_step, status)
- messages: 聊天面板里展示的会话消息 (role, kind, content, created_at)

故事 / 角色 / 分页等结构化数据全部以 JSONB 存在 sessions 的 columns 里，
免得改 schema 改一万次（产品早期阶段，模型字段还在演化）。
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .config import get_settings

logger = logging.getLogger(__name__)

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS sessions (
        id            UUID PRIMARY KEY,
        theme         TEXT NOT NULL,
        current_step  TEXT NOT NULL DEFAULT 'story',
        status        TEXT NOT NULL DEFAULT 'pending',
        settings      JSONB NOT NULL DEFAULT '{}'::jsonb,
        story         JSONB,
        characters    JSONB,
        pages         JSONB,
        last_error    TEXT,
        created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS messages (
        id            UUID PRIMARY KEY,
        session_id    UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
        role          TEXT NOT NULL,
        kind          TEXT NOT NULL,
        content       JSONB NOT NULL,
        created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS messages_session_idx ON messages(session_id, created_at)",
]


async def _ensure_database_exists() -> None:
    """连到默认 postgres 库，如果目标库不存在就 CREATE DATABASE。

    SQLAlchemy 默认会用事务包 DDL，但 CREATE DATABASE 不能跑在事务里 ——
    所以这里手动用 isolation_level=AUTOCOMMIT。
    """
    settings = get_settings()
    if not settings.pg_auto_create:
        return
    admin = create_async_engine(
        settings.admin_database_url, isolation_level="AUTOCOMMIT"
    )
    try:
        async with admin.connect() as conn:
            exists = await conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :n"),
                {"n": settings.pg_database},
            )
            if not exists:
                logger.info("creating database %s", settings.pg_database)
                # 数据库名不能参数化，需直接拼接 —— 但来源是 env，可控
                await conn.execute(text(f'CREATE DATABASE "{settings.pg_database}"'))
    finally:
        await admin.dispose()


async def init_db() -> None:
    """启动时调用：建库（如需）+ 建表。"""
    global _engine, _session_factory
    await _ensure_database_exists()
    settings = get_settings()
    _engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    async with _engine.begin() as conn:
        for stmt in SCHEMA_STATEMENTS:
            await conn.execute(text(stmt))
    logger.info("db ready: %s", settings.database_url.split("@")[-1])


async def close_db() -> None:
    global _engine, _session_factory
    if _engine:
        await _engine.dispose()
    _engine = None
    _session_factory = None


def session_factory() -> async_sessionmaker[AsyncSession]:
    if _session_factory is None:
        raise RuntimeError("DB not initialized; call init_db() in lifespan")
    return _session_factory


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency."""
    async with session_factory()() as session:
        yield session
