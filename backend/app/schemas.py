"""Pydantic schemas.

设计原则：
1. 所有 LLM 产出的字段都尽量「容错」—— LLM 经常返回 null / 漏字段 / 类型错位，
   这里通过 BeforeValidator + Optional + default 让 schema 不会因为一个 null 整本崩溃。
2. 故事级必填字段（id/name/role/title/...）保持严格 —— 这些缺失就是真的废了。
3. 输出结构与前端展示一一对应；不增加只用于内部的字段，复杂度往 service 层推。
"""
from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID, uuid4
from datetime import datetime

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


# ---------------------------------------------------------------------------
# Coercion helpers - LLM 输出兜底
# ---------------------------------------------------------------------------

def _coerce_str(v: Any) -> str:
    """None / 数字 / 布尔 → string；list/dict 用 str() 序列化。"""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return str(v)


def _coerce_opt_str(v: Any) -> str | None:
    """None / "" → None；其它走 str()。"""
    if v is None:
        return None
    s = v if isinstance(v, str) else str(v)
    return s if s.strip() else None


def _coerce_str_list(v: Any) -> list[str]:
    """None / "" → []；单 string → [string]；保留其它 list。"""
    if v is None or v == "":
        return []
    if isinstance(v, str):
        return [v]
    if isinstance(v, list):
        return [s if isinstance(s, str) else str(s) for s in v if s is not None]
    return []


def _coerce_bool(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in {"true", "yes", "1"}
    return bool(v)


FlexStr = Annotated[str, BeforeValidator(_coerce_str)]
FlexOptStr = Annotated[str | None, BeforeValidator(_coerce_opt_str)]
FlexList = Annotated[list[str], BeforeValidator(_coerce_str_list)]
FlexBool = Annotated[bool, BeforeValidator(_coerce_bool)]


# ---------------------------------------------------------------------------
# Story
# ---------------------------------------------------------------------------

class Story(BaseModel):
    title: str = Field(..., description="绘本标题，<= 20 字")
    subtitle: FlexOptStr = None
    summary: FlexStr = Field(..., description="80-150 字故事梗概")
    theme: FlexStr = Field(..., description="核心主题，如 勇气/友谊/成长")
    target_age: FlexStr = Field(..., alias="targetAge", description="如 `3-6 岁`")
    mood: FlexStr = Field(..., description="英文小写关键词，如 warm dreamy adventurous")
    art_style: FlexStr = Field(..., alias="artStyle")
    total_pages: int = Field(..., alias="totalPages", ge=4, le=12)
    moral_takeaway: FlexStr = Field(..., alias="moralTakeaway")

    model_config = ConfigDict(populate_by_name=True)


# ---------------------------------------------------------------------------
# Character
# ---------------------------------------------------------------------------

CharacterRole = Literal["main", "supporting", "antagonist", "mentor", "sidekick"]


class CharacterAppearance(BaseModel):
    species: FlexStr = ""
    age: FlexStr = ""
    hair_color: FlexStr = Field("", alias="hairColor")
    hair_style: FlexStr = Field("", alias="hairStyle")
    eye_color: FlexStr = Field("", alias="eyeColor")
    skin_tone: FlexStr = Field("", alias="skinTone")
    height: FlexStr = ""
    glasses: FlexBool = False
    distinctive_features: FlexList = Field(default_factory=list, alias="distinctiveFeatures")

    model_config = ConfigDict(populate_by_name=True)


class CharacterClothing(BaseModel):
    top: FlexStr = ""
    bottom: FlexStr = ""
    footwear: FlexStr = ""
    accessories: FlexList = Field(default_factory=list)
    main_color: FlexStr = Field("", alias="mainColor")

    model_config = ConfigDict(populate_by_name=True)


class Character(BaseModel):
    id: str
    name: str
    role: CharacterRole = "main"
    one_liner: FlexStr = Field("", alias="oneLiner")
    appearance: CharacterAppearance = Field(default_factory=CharacterAppearance)
    clothing: CharacterClothing = Field(default_factory=CharacterClothing)
    personality: FlexList = Field(default_factory=list)
    visual_keywords: FlexList = Field(default_factory=list, alias="visualKeywords")

    model_config = ConfigDict(populate_by_name=True)


class CharactersBundle(BaseModel):
    characters: list[Character] = Field(..., min_length=1, max_length=3)


# ---------------------------------------------------------------------------
# Scene + Page
# ---------------------------------------------------------------------------

class Scene(BaseModel):
    location: FlexStr = ""
    time_of_day: FlexStr = Field("", alias="timeOfDay")
    weather: FlexOptStr = None
    mood: FlexStr = ""
    action: FlexStr = ""
    characters: FlexList = Field(default_factory=list)
    camera_shot: FlexStr = Field("", alias="cameraShot")
    lighting: FlexStr = ""

    model_config = ConfigDict(populate_by_name=True)


class Page(BaseModel):
    page_number: int = Field(..., alias="pageNumber", ge=1)
    narration: FlexStr = ""
    scene: Scene = Field(default_factory=Scene)
    image_prompt: FlexOptStr = Field(None, alias="imagePrompt")
    image_url: FlexOptStr = Field(None, alias="imageUrl")

    model_config = ConfigDict(populate_by_name=True)


# ---------------------------------------------------------------------------
# Provider settings (user 在前端设置面板填的覆盖)
# ---------------------------------------------------------------------------

class TextProviderSettings(BaseModel):
    base_url: FlexOptStr = Field(None, alias="baseURL")
    api_key: FlexOptStr = Field(None, alias="apiKey")
    model: FlexOptStr = None

    model_config = ConfigDict(populate_by_name=True)


class ImageProviderSettings(BaseModel):
    provider: FlexOptStr = None  # auto | openai | minimax
    base_url: FlexOptStr = Field(None, alias="baseURL")
    api_key: FlexOptStr = Field(None, alias="apiKey")
    model: FlexOptStr = None
    size: FlexOptStr = None

    model_config = ConfigDict(populate_by_name=True)


class ProviderSettings(BaseModel):
    text: TextProviderSettings | None = None
    image: ImageProviderSettings | None = None

    model_config = ConfigDict(populate_by_name=True)


# ---------------------------------------------------------------------------
# Session / Message
# ---------------------------------------------------------------------------

StepName = Literal["story", "characters", "pages", "prompts", "images", "done"]
SessionStatus = Literal["pending", "awaiting_review", "running", "done", "error"]
MessageRole = Literal["system", "user", "assistant"]
MessageKind = Literal[
    "theme",
    "story",
    "characters",
    "pages",
    "prompts",
    "images",
    "note",
    "error",
    "edit",
    "review",
]


class MessageContent(BaseModel):
    """统一的消息内容：text + 可选 data。
    - text 给气泡显示用
    - data 是结构化数据（story / 角色 / 页 etc），前端可富文本展示
    """
    text: str = ""
    data: Any | None = None


class MessageOut(BaseModel):
    id: UUID
    session_id: UUID
    role: MessageRole
    kind: MessageKind
    content: MessageContent
    created_at: datetime


class SessionOut(BaseModel):
    id: UUID
    theme: str
    current_step: StepName
    status: SessionStatus
    settings: ProviderSettings = Field(default_factory=ProviderSettings)
    story: Story | None = None
    characters: list[Character] | None = None
    pages: list[Page] | None = None
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime
    messages: list[MessageOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------

class CreateSessionRequest(BaseModel):
    theme: str
    settings: ProviderSettings | None = None


class EditRequest(BaseModel):
    """编辑当前 step 的结果。content 字段是该 step 的完整结构化数据，
    UI 用 form 表单收集，直接覆盖 sessions.<step>。
    """
    data: dict[str, Any]


class TestRequest(BaseModel):
    settings: ProviderSettings | None = None


def new_uuid() -> UUID:
    return uuid4()
