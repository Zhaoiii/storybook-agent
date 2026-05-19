"""LLM 服务 —— 围绕 OpenAI 兼容 chat completions 的两个能力：

1. stream_text() —— 字符流（异步生成器），用于前端实时展示「正在思考」
2. call_structured() —— 强制返回结构化 JSON：
     a. 字符流收集成完整文本
     b. 智能从文本里提取 JSON 子串（去围栏、按括号匹配）
     c. JSON.loads 失败 → json-repair 修复
     d. Pydantic 校验失败 → 把错误反馈给模型，让它重试

为什么不用 OpenAI 的 tool calling / response_format=json_schema？
- 很多 OpenAI 兼容服务（MiniMax、自部署、第三方代理）实现不一致
- 直接 chat + 强 prompt + 客户端解析最稳，模型无关
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import AsyncIterator, Callable, Type, TypeVar

import json_repair
from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from .provider_settings import ResolvedTextSettings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


@dataclass
class StructuredCallError(Exception):
    message: str
    last_raw: str = ""
    attempts: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return self.message


def _make_client(s: ResolvedTextSettings) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=s.api_key,
        base_url=s.base_url,
    )


def _system_with_rules(system: str, feedback: str = "") -> str:
    """system prompt 上拼通用 JSON 规则。"""
    return f"""{system}

【输出格式硬规则】
- 只输出一个合法 JSON 对象（顶层是 {{ 开头 }} 结尾）
- 不要在 JSON 前后写任何解释文字或自然语言
- 不要使用 ```json 或 ``` 代码围栏
- 字段不适用时省略字段名，不要返回 null
- 字符串数组就给数组（哪怕只有一个元素也要 ["x"]）{feedback}"""


# ---------------------------------------------------------------------------
# 1. 字符流（前端实时展示）
# ---------------------------------------------------------------------------

async def stream_text(
    settings: ResolvedTextSettings,
    system: str,
    user: str,
    *,
    temperature: float = 0.8,
    max_tokens: int | None = None,
) -> AsyncIterator[str]:
    """异步生成器，逐字符 yield 模型输出。"""
    client = _make_client(settings)
    try:
        stream = await client.chat.completions.create(
            model=settings.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            piece = getattr(delta, "content", None)
            if piece:
                yield piece
    finally:
        await client.close()


# ---------------------------------------------------------------------------
# 2. 结构化输出（外部调用方关心：完整文本 + 解析后的 pydantic 实例）
# ---------------------------------------------------------------------------

async def call_structured(
    settings: ResolvedTextSettings,
    schema: Type[T],
    *,
    system: str,
    user: str,
    temperature: float = 0.7,
    max_tokens: int | None = None,
    max_attempts: int = 3,
    on_token: Callable[[str], None] | None = None,
) -> tuple[T, str]:
    """走 stream → 解析 → 校验 → (失败) 反馈重试。

    on_token: 可选回调，每次拿到 token 就调一次，方便前端 SSE 同步推送给浏览器。

    返回：(解析后的 pydantic 实例, 最后一次的原始文本)
    """
    attempts: list[str] = []
    last_raw = ""

    for attempt in range(1, max_attempts + 1):
        feedback = ""
        if attempt > 1 and attempts:
            feedback = f"\n\n【重要】上一次输出无法解析，原因：{attempts[-1]}\n请严格按 JSON 输出，不要解释，字段不适用时省略不要写 null。"

        full_system = _system_with_rules(system, feedback)

        buf: list[str] = []
        try:
            async for piece in stream_text(
                settings,
                full_system,
                user,
                temperature=temperature,
                max_tokens=max_tokens,
            ):
                buf.append(piece)
                if on_token is not None:
                    on_token(piece)
        except Exception as e:
            reason = f"LLM call failed: {type(e).__name__}: {e}"
            attempts.append(reason)
            if attempt >= max_attempts:
                raise StructuredCallError(reason, last_raw, attempts) from e
            continue

        raw = "".join(buf)
        last_raw = raw
        candidate = _extract_json(raw)

        try:
            parsed_obj = json.loads(candidate)
        except json.JSONDecodeError:
            # 用 json-repair 修复
            try:
                repaired = json_repair.repair_json(candidate)
                parsed_obj = json.loads(repaired)
            except Exception as e2:
                reason = (
                    f"JSON parse/repair failed: {e2}; "
                    f"raw head: {raw[:160].replace(chr(10), ' ')}"
                )
                attempts.append(reason)
                if attempt >= max_attempts:
                    raise StructuredCallError(
                        f"Could not parse JSON after {attempt} attempts",
                        last_raw,
                        attempts,
                    )
                continue

        try:
            return schema.model_validate(parsed_obj), raw
        except ValidationError as e:
            issues = e.errors()[:5]
            summary = "; ".join(
                f"{'.'.join(str(x) for x in i['loc']) or '<root>'} ({i['type']}): {i['msg']}"
                for i in issues
            )
            reason = f"Schema validation failed: {summary}"
            attempts.append(reason)
            if attempt >= max_attempts:
                raise StructuredCallError(
                    f"Schema validation failed after {attempt} attempts: {summary}",
                    last_raw,
                    attempts,
                )
            continue

    raise StructuredCallError(
        f"Exhausted {max_attempts} attempts", last_raw, attempts
    )


# ---------------------------------------------------------------------------
# JSON 提取 —— 从模型输出里捞出最可能的 JSON 子串
# ---------------------------------------------------------------------------

def _extract_json(text: str) -> str:
    s = text.strip()
    # 去最外层 markdown 围栏
    if s.startswith("```"):
        s = s[3:]
        if s.lower().startswith("json"):
            s = s[4:]
        s = s.lstrip("\r\n ")
    if s.endswith("```"):
        s = s[:-3].rstrip()

    first_obj = s.find("{")
    first_arr = s.find("[")
    if first_obj < 0 and first_arr < 0:
        return s
    if first_obj < 0:
        start = first_arr
    elif first_arr < 0:
        start = first_obj
    else:
        start = min(first_obj, first_arr)

    open_c = s[start]
    close_c = "}" if open_c == "{" else "]"
    depth = 0
    in_string = False
    escape = False
    end = -1
    for i in range(start, len(s)):
        c = s[i]
        if escape:
            escape = False
            continue
        if c == "\\":
            escape = True
            continue
        if c == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                end = i
                break
    if end > start:
        return s[start : end + 1]
    return s[start:]  # 被截断；交给 json-repair


# ---------------------------------------------------------------------------
# 测试连通性（test endpoint 用）
# ---------------------------------------------------------------------------

async def ping_text(settings: ResolvedTextSettings) -> str:
    """让模型回一个短词，验证 baseURL/apiKey/model 通。"""
    client = _make_client(settings)
    try:
        resp = await client.chat.completions.create(
            model=settings.model,
            messages=[{"role": "user", "content": 'Reply with exactly the word "pong".'}],
            max_tokens=8,
            temperature=0,
        )
        return (resp.choices[0].message.content or "").strip()
    finally:
        await client.close()
