"""PDF 导出 —— 用 reportlab 把 Story + Pages 渲染成 A4 PDF。

- 封面：标题 / 副标题 / 主题
- 每页：图片 + 旁白
- 嵌入 PingFang（系统 CJK 字体）以支持中文；fallback 到 Helvetica
"""
from __future__ import annotations

import io
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from ..schemas import Page, Story
from .image import absolute_image_path

_CN_FONT_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
]

_FONT_NAME = "Helvetica"


def _try_register_cjk_font() -> str:
    global _FONT_NAME
    if _FONT_NAME != "Helvetica":
        return _FONT_NAME
    for path in _CN_FONT_CANDIDATES:
        p = Path(path)
        if p.exists():
            try:
                pdfmetrics.registerFont(TTFont("CJK", str(p), subfontIndex=0))
                _FONT_NAME = "CJK"
                return _FONT_NAME
            except Exception:
                continue
    return _FONT_NAME


def build_pdf(story: Story, pages: list[Page]) -> bytes:
    font = _try_register_cjk_font()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    # --- 封面 ---
    c.setFillColorRGB(0.98, 0.96, 0.93)
    c.rect(0, 0, width, height, fill=1, stroke=0)
    c.setFillColorRGB(0.1, 0.1, 0.18)
    c.setFont(font, 28)
    c.drawString(20 * mm, height - 60 * mm, story.title)
    if story.subtitle:
        c.setFont(font, 14)
        c.setFillColorRGB(0.3, 0.3, 0.4)
        c.drawString(20 * mm, height - 75 * mm, story.subtitle)
    c.setFont(font, 12)
    c.setFillColorRGB(0.4, 0.4, 0.45)
    c.drawString(20 * mm, height - 95 * mm, f"主题: {story.theme}")
    c.drawString(20 * mm, height - 105 * mm, f"适读: {story.target_age}")
    c.showPage()

    # --- 内页 ---
    text_style = ParagraphStyle(
        "narration",
        fontName=font,
        fontSize=14,
        leading=20,
        textColor=(0.15, 0.15, 0.22),
    )
    for page in pages:
        c.setFillColorRGB(0.98, 0.96, 0.93)
        c.rect(0, 0, width, height, fill=1, stroke=0)

        # 图片
        if page.image_url:
            local = absolute_image_path(page.image_url)
            if local and local.exists():
                try:
                    max_w = width - 40 * mm
                    max_h = height * 0.55
                    img_top = height - 20 * mm
                    c.drawImage(
                        str(local),
                        20 * mm,
                        img_top - max_h,
                        width=max_w,
                        height=max_h,
                        preserveAspectRatio=True,
                        anchor="n",
                        mask="auto",
                    )
                except Exception as e:
                    c.setFont(font, 10)
                    c.setFillColorRGB(0.6, 0.3, 0.3)
                    c.drawString(20 * mm, height - 30 * mm, f"[image error: {e}]")

        # 旁白
        story_p = Paragraph(_escape(page.narration or ""), text_style)
        avail_w = width - 40 * mm
        avail_h = height * 0.3
        w_used, h_used = story_p.wrap(avail_w, avail_h)
        story_p.drawOn(c, 20 * mm, 50 * mm)

        # 页码
        c.setFont(font, 10)
        c.setFillColorRGB(0.5, 0.5, 0.55)
        c.drawCentredString(width / 2, 15 * mm, str(page.page_number))

        c.showPage()

    c.save()
    return buf.getvalue()


def _escape(s: str) -> str:
    # reportlab Paragraph 支持 HTML-like 标签，要转义
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )
