"""FastAPI app entry. Run with: uvicorn app.main:app --reload"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# 必须在导入 app.config 之前加载 .env
load_dotenv()

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from .config import get_settings  # noqa: E402
from .db import close_db, init_db  # noqa: E402
from .routes import router  # noqa: E402


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    s = get_settings()
    Path(s.generated_dir).mkdir(parents=True, exist_ok=True)
    yield
    await close_db()


app = FastAPI(title="Storybook Agent", lifespan=lifespan)

s = get_settings()
# 立刻创建静态目录，避免 StaticFiles 启动失败
Path(s.generated_dir).mkdir(parents=True, exist_ok=True)

app.add_middleware(
    CORSMiddleware,
    allow_origins=s.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# /static/* 服务已生成的图片
app.mount(
    "/static",
    StaticFiles(directory=str(Path(s.generated_dir).resolve())),
    name="static",
)

app.include_router(router)


@app.get("/healthz")
async def healthz():
    return {"ok": True}
