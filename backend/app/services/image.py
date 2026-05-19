"""图片生成：根据 provider 派发到 openai 或 minimax 协议。

落盘策略：所有图片以 PNG 写入 GENERATED_DIR，返回相对 URL `/static/<filename>`。
前端能直接 <img> 显示，PDF 也能读原始字节。
"""
from __future__ import annotations

import base64
import logging
import secrets
from pathlib import Path
from typing import Awaitable, Callable

import httpx
from openai import AsyncOpenAI

from ..config import get_settings
from .provider_settings import ResolvedImageSettings, resolve_image, resolve_text
from ..schemas import ImageProviderSettings, TextProviderSettings

logger = logging.getLogger(__name__)


def _aspect_ratio_for(size: str) -> str:
    return {
        "1024x1024": "1:1",
        "1024x1536": "2:3",
        "1536x1024": "3:2",
        "auto": "1:1",
    }.get(size, "1:1")


def _resolve_minimax_endpoint(base_url: str | None) -> str:
    """兼容用户填 base / 整段 endpoint 等多种形态。"""
    raw = (base_url or "https://api.minimaxi.com/v1").rstrip("/")
    if raw.endswith("/image_generation"):
        return raw
    # 形如 .../v{n}
    parts = raw.split("/")
    if parts and parts[-1].startswith("v") and parts[-1][1:].isdigit():
        return f"{raw}/image_generation"
    return f"{raw}/v1/image_generation"


async def _generate_bytes_openai(prompt: str, s: ResolvedImageSettings) -> bytes:
    client = AsyncOpenAI(api_key=s.api_key, base_url=s.base_url)
    try:
        resp = await client.images.generate(
            model=s.model,
            prompt=prompt,
            size=s.size,
            n=1,
        )
        item = resp.data[0] if resp.data else None
        if item is None:
            raise RuntimeError("OpenAI Image API returned no data")
        if item.b64_json:
            return base64.b64decode(item.b64_json)
        if item.url:
            async with httpx.AsyncClient(timeout=60) as h:
                r = await h.get(item.url)
                r.raise_for_status()
                return r.content
        raise RuntimeError("OpenAI Image API returned neither b64_json nor url")
    finally:
        await client.close()


async def _generate_bytes_minimax(prompt: str, s: ResolvedImageSettings) -> bytes:
    endpoint = _resolve_minimax_endpoint(s.base_url)
    body = {
        "model": s.model,
        "prompt": prompt,
        "aspect_ratio": _aspect_ratio_for(s.size),
        "response_format": "base64",
        "n": 1,
    }
    headers = {
        "Authorization": f"Bearer {s.api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=120) as h:
        r = await h.post(endpoint, json=body, headers=headers)
        if r.status_code >= 400:
            raise RuntimeError(
                f"MiniMax image API {r.status_code} at {endpoint}: {r.text[:500]}"
            )
        data = r.json()
        base_resp = data.get("base_resp") or {}
        if base_resp.get("status_code") not in (None, 0):
            raise RuntimeError(
                f"MiniMax error {base_resp['status_code']}: {base_resp.get('status_msg')}"
            )
        b64_list = (data.get("data") or {}).get("image_base64") or []
        if not b64_list:
            raise RuntimeError(
                f"MiniMax response missing data.image_base64: {str(data)[:300]}"
            )
        return base64.b64decode(b64_list[0])


async def generate_image_bytes(
    prompt: str,
    image_overrides: ImageProviderSettings | None,
    text_overrides: TextProviderSettings | None,
) -> tuple[bytes, ResolvedImageSettings]:
    """返回 (图片字节, 实际生效的设置) —— 方便上层日志和测试展示。"""
    text_fb = None
    try:
        text_fb = resolve_text(text_overrides)
    except ValueError:
        pass
    resolved = resolve_image(image_overrides, text_fb)

    if resolved.provider == "minimax":
        data = await _generate_bytes_minimax(prompt, resolved)
    else:
        data = await _generate_bytes_openai(prompt, resolved)
    return data, resolved


def persist_image(data: bytes) -> str:
    """落盘 + 返回 /static/<file> 形式的相对 URL。"""
    s = get_settings()
    out_dir = Path(s.generated_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    fname = f"page-{secrets.token_hex(6)}.png"
    (out_dir / fname).write_bytes(data)
    return f"/static/{fname}"


def absolute_image_path(rel_url: str) -> Path | None:
    """`/static/xxx.png` → 本地绝对路径；其它返回 None。"""
    if not rel_url.startswith("/static/"):
        return None
    s = get_settings()
    return Path(s.generated_dir).resolve() / rel_url[len("/static/"):]


async def generate_image(
    prompt: str,
    image_overrides: ImageProviderSettings | None,
    text_overrides: TextProviderSettings | None,
) -> tuple[str, ResolvedImageSettings]:
    """生成 + 落盘 + 返回 url。"""
    data, resolved = await generate_image_bytes(prompt, image_overrides, text_overrides)
    return persist_image(data), resolved
