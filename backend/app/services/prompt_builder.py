"""Prompt Builder：把 Character Sheet + Scene + Style 合并为最终图像 prompt。

设计原则：
- 纯函数；无副作用；不调 LLM
- 任何字段为空/None 都跳过，不会输出 "wearing (空), (空)" 这种空洞片段
- 角色描述放在 scene 之前 —— 角色一致性优先
"""
from __future__ import annotations

from ..schemas import Character, Page, Story
from .prompts import GLOBAL_IMAGE_STYLE_TOKENS, IMAGE_AVOID_TOKENS


def build_image_prompt(*, story: Story, characters: list[Character], page: Page) -> str:
    char_map = {c.id: c for c in characters}
    present = [char_map[i] for i in page.scene.characters if i in char_map]

    blocks: list[str] = []
    blocks.extend(_describe_character(c) for c in present)
    blocks.append(_describe_scene(page))

    style = ", ".join(
        [
            *GLOBAL_IMAGE_STYLE_TOKENS,
            story.art_style,
            f"mood: {story.mood}",
        ]
    )
    blocks.append(style)
    blocks.append(", ".join(IMAGE_AVOID_TOKENS))

    return ". ".join(b for b in blocks if b)


def _describe_character(c: Character) -> str:
    a = c.appearance
    cl = c.clothing

    paren_inside = ", ".join(x for x in [a.species, a.age] if x)
    identity = f"{c.name} ({paren_inside})" if paren_inside else c.name

    hair = " ".join(x for x in [a.hair_color, a.hair_style] if x)

    eye = f"{a.eye_color} eyes" if a.eye_color else ""
    skin = f"{a.skin_tone} skin" if a.skin_tone else ""

    glasses = "wearing round glasses" if a.glasses else ""
    features = ", ".join(a.distinctive_features) if a.distinctive_features else ""

    outfit_parts = [x for x in [cl.top, cl.bottom] if x]
    outfit_str = " and ".join(outfit_parts)
    outfit = ", ".join(
        x for x in [f"wearing {outfit_str}" if outfit_str else "", cl.footwear] if x
    )

    accessories = (
        f"accessories: {', '.join(cl.accessories)}" if cl.accessories else ""
    )
    dominant = f"dominant color {cl.main_color}" if cl.main_color else ""
    keywords = ", ".join(c.visual_keywords) if c.visual_keywords else ""

    parts = [identity, hair, eye, skin, glasses, features, outfit, accessories, dominant, keywords]
    return ", ".join(p for p in parts if p)


def _describe_scene(page: Page) -> str:
    s = page.scene
    parts = [
        f"Scene: {s.location}" if s.location else "",
        f"time: {s.time_of_day}" if s.time_of_day else "",
        f"weather: {s.weather}" if s.weather else "",
        f"mood {s.mood}" if s.mood else "",
        f"action: {s.action}" if s.action else "",
        f"camera: {s.camera_shot}" if s.camera_shot else "",
        f"lighting: {s.lighting}" if s.lighting else "",
    ]
    return ", ".join(p for p in parts if p)
