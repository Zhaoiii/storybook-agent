"""Prompt 模板集合。

每个步骤一对：SYSTEM_PROMPT + build_xxx_user_prompt()。
拆开是因为：
- system 是固定指令（描述任务、字段、输出格式）
- user 是动态填料（主题 / 故事 / 角色 ...）
"""
from __future__ import annotations

from typing import Iterable

from ..schemas import Character, Story


# ---------------------------------------------------------------------------
# Story
# ---------------------------------------------------------------------------

STORY_SYSTEM_PROMPT = """你是一名儿童绘本作家与编辑。

你的任务是根据用户给定的主题，规划出一本短篇绘本的整体设定。

要求：
- 故事必须健康、温暖、积极向上，适合 3-9 岁儿童。
- title 简短、有画面感（不超过 20 个汉字或英文单词）。
- summary 控制在 80-150 字，写清「主角是谁、面临什么、最后获得什么」。
- totalPages 在 6-10 页之间，依据故事节奏决定。
- mood / artStyle 用英文小写关键词，方便后续图像 prompt 复用。
- moralTakeaway 用一句话点题。

返回 JSON 字段：
  title, subtitle (optional), summary, theme, targetAge, mood, artStyle, totalPages, moralTakeaway"""


def build_story_user_prompt(theme: str) -> str:
    return f"主题：{theme}\n\n请按 schema 输出。"


# ---------------------------------------------------------------------------
# Characters
# ---------------------------------------------------------------------------

CHARACTER_SYSTEM_PROMPT = """你是一名绘本角色设计师。

任务：阅读绘本设定，输出 1-3 个角色（含一名 main 主角）。

返回 JSON：
  { "characters": [ { id, name, role, oneLiner, appearance:{...}, clothing:{...}, personality:[], visualKeywords:[] } ] }

字段细则：
- id：kebab-case，例如 "mina", "old-tortoise"
- role: main / supporting / mentor / sidekick / antagonist
- appearance.species：必填，例如 "human girl", "red fox"
- appearance 其余字段：具体可视化的词组，不要空泛词
- clothing.mainColor：角色主色调，全书一致
- 动物裸毛时 top/bottom/footwear 可写 "natural fur"
- visualKeywords：3-6 个英文短语，喂图像模型用

避免：
- 不要写台词/情节
- 不要凑数加角色，2 个就够大多数情况"""


def build_character_user_prompt(story: Story) -> str:
    return f"""绘本设定：
标题：{story.title}
梗概：{story.summary}
主题：{story.theme}
情绪基调：{story.mood}
画风：{story.art_style}
适读年龄：{story.target_age}
总页数：{story.total_pages}

请按 schema 输出 1-3 个角色的完整设定。"""


# ---------------------------------------------------------------------------
# Single Page
# ---------------------------------------------------------------------------

SINGLE_PAGE_SYSTEM_PROMPT = """你是一名绘本编剧 + 分镜师。

任务：根据「故事设定 + 角色 + 已写完的页」，写出【一页】内容。

返回 JSON：
  { pageNumber, narration, scene: { location, timeOfDay, weather?, mood, action, characters:[], cameraShot, lighting } }

要求：
- 只输出当前页，不要写其它页
- pageNumber 必须等于用户指定的值
- scene.characters 必须是已给定的角色 id 数组的子集；如无角色出场可给空数组
- narration 1-3 句，简洁清晰，适合儿童朗读
- narration 与已写完的页连贯，不要重复前文
- 不要写 imagePrompt（省略字段）"""


def build_single_page_user_prompt(
    *,
    story: Story,
    characters: list[Character],
    page_number: int,
    previous_narrations: Iterable[str],
) -> str:
    char_block = "\n".join(
        f"- id={c.id}, name={c.name}, role={c.role}, oneLiner={c.one_liner}"
        for c in characters
    )
    prev_list = list(previous_narrations)
    if prev_list:
        prev_block = "\n".join(f"  Page {i+1}: {n}" for i, n in enumerate(prev_list))
    else:
        prev_block = "  (这是第 1 页，前面没有内容)"

    pos_hint = _position_hint(page_number, story.total_pages)

    return f"""绘本设定：
标题：{story.title}
梗概：{story.summary}
主题：{story.theme}
情绪基调：{story.mood}
道德落点：{story.moral_takeaway}
适读年龄：{story.target_age}
总页数：{story.total_pages}

可用角色（scene.characters 只能引用以下 id）：
{char_block}

已写完的页（旁白回顾，不要重复或矛盾）：
{prev_block}

【请只输出第 {page_number} 页】（共 {story.total_pages} 页，本页位置：{pos_hint}）"""


def _position_hint(n: int, total: int) -> str:
    if n == 1:
        return "开篇 —— 引入角色与场景，制造好奇"
    if n == total:
        return "结尾 —— 收束情节，呼应主题与道德落点"
    if n == total - 1:
        return "高潮余韵 —— 情绪转向、铺垫结尾"
    mid = round(total / 2)
    if n == mid:
        return "中段转折 —— 制造冲突或惊喜"
    if n < mid:
        return "发展 —— 推进情节"
    return "走向结尾 —— 解决冲突"


# ---------------------------------------------------------------------------
# Image prompt (确定性，无 LLM)
# ---------------------------------------------------------------------------

GLOBAL_IMAGE_STYLE_TOKENS = [
    "children storybook illustration",
    "soft watercolor texture",
    "warm color palette",
    "gentle lighting",
    "clean composition",
    "detailed but not photorealistic",
]
IMAGE_AVOID_TOKENS = [
    "no text",
    "no watermark",
    "no logo",
    "no extra limbs",
]
