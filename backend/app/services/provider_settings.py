"""把「前端覆盖 + env 默认」合并为最终生效的 ResolvedTextSettings / ResolvedImageSettings。

优先级（高 → 低）：
  前端 ProviderSettings  →  .env / OS env  →  代码内置默认
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..config import get_settings
from ..schemas import (
    ImageProviderSettings,
    ProviderSettings,
    TextProviderSettings,
)


ImageProviderName = Literal["openai", "minimax"]


@dataclass
class ResolvedTextSettings:
    api_key: str
    base_url: str | None
    model: str


@dataclass
class ResolvedImageSettings:
    provider: ImageProviderName
    api_key: str
    base_url: str | None
    model: str
    size: str  # "1024x1024" | "1024x1536" | "1536x1024" | "auto"


OPENAI_DEFAULT_IMAGE_MODEL = "gpt-image-1"
MINIMAX_DEFAULT_IMAGE_MODEL = "image-01"
MINIMAX_DEFAULT_BASE_URL = "https://api.minimaxi.com/v1"
IMAGE_DEFAULT_SIZE = "1024x1024"


def _pick(*candidates: str | None) -> str | None:
    """返回第一个非空的；空白字符串视为未填。"""
    for c in candidates:
        if c is None:
            continue
        if isinstance(c, str) and c.strip():
            return c.strip()
    return None


def resolve_text(overrides: TextProviderSettings | None = None) -> ResolvedTextSettings:
    s = get_settings()
    api_key = _pick(
        overrides.api_key if overrides else None,
        s.openai_text_api_key,
    )
    if not api_key:
        raise ValueError(
            "Text API key missing. Set OPENAI_TEXT_API_KEY in .env or fill it in the Settings panel."
        )
    base_url = _pick(
        overrides.base_url if overrides else None,
        s.openai_text_base_url,
    )
    model = _pick(
        overrides.model if overrides else None,
        s.openai_text_model,
    ) or "gpt-4o-mini"
    return ResolvedTextSettings(api_key=api_key, base_url=base_url, model=model)


def resolve_image(
    overrides: ImageProviderSettings | None = None,
    text_fallback: ResolvedTextSettings | None = None,
) -> ResolvedImageSettings:
    s = get_settings()
    api_key = _pick(
        overrides.api_key if overrides else None,
        s.openai_image_api_key,
        text_fallback.api_key if text_fallback else None,
        s.openai_text_api_key,
    )
    if not api_key:
        raise ValueError(
            "Image API key missing. Set OPENAI_IMAGE_API_KEY (or text fallback) in .env or Settings panel."
        )

    raw_provider = _pick(
        overrides.provider if overrides else None,
        s.openai_image_provider,
    )
    raw_base_url = _pick(
        overrides.base_url if overrides else None,
        s.openai_image_base_url,
    )
    raw_model = _pick(
        overrides.model if overrides else None,
        s.openai_image_model,
    )

    provider = _resolve_provider(raw_provider, raw_base_url, raw_model)

    base_url = raw_base_url or (
        MINIMAX_DEFAULT_BASE_URL
        if provider == "minimax"
        else (text_fallback.base_url if text_fallback else s.openai_text_base_url)
    )
    model = raw_model or (
        MINIMAX_DEFAULT_IMAGE_MODEL if provider == "minimax" else OPENAI_DEFAULT_IMAGE_MODEL
    )
    size = (
        _pick(
            overrides.size if overrides else None,
            s.openai_image_size,
        )
        or IMAGE_DEFAULT_SIZE
    )
    if size not in {"1024x1024", "1024x1536", "1536x1024", "auto"}:
        size = IMAGE_DEFAULT_SIZE

    return ResolvedImageSettings(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        model=model,
        size=size,
    )


def _resolve_provider(
    raw: str | None, base_url: str | None, model: str | None
) -> ImageProviderName:
    if raw in {"openai", "minimax"}:
        return raw  # type: ignore[return-value]
    url = (base_url or "").lower()
    m = (model or "").lower()
    if "minimax" in url or m.startswith("image-0"):
        return "minimax"
    return "openai"


# 便捷入口：合并 ProviderSettings → (resolved_text, resolved_image)
def resolve_both(
    p: ProviderSettings | None,
) -> tuple[ResolvedTextSettings | None, ResolvedImageSettings | None]:
    text = None
    try:
        text = resolve_text(p.text if p else None)
    except ValueError:
        # 文本缺 key 不强求；上游决定要不要报错
        pass
    image = None
    try:
        image = resolve_image(p.image if p else None, text)
    except ValueError:
        pass
    return text, image
