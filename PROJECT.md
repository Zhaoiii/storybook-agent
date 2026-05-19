# Storybook Agent — 项目文档

> AI 驱动的儿童绘本生成系统，通过多步骤交互流水线，从主题到完整 PDF 一键生成。

---

## 目录

1. [项目概述](#1-项目概述)
2. [技术栈](#2-技术栈)
3. [架构总览](#3-架构总览)
4. [目录结构](#4-目录结构)
5. [后端详解](#5-后端详解)
   - 5.1 [启动入口](#51-启动入口)
   - 5.2 [配置管理](#52-配置管理)
   - 5.3 [数据库层](#53-数据库层)
   - 5.4 [数据模型 (Schemas)](#54-数据模型-schemas)
   - 5.5 [HTTP 路由](#55-http-路由)
   - 5.6 [数据访问层 (Repository)](#56-数据访问层-repository)
   - 5.7 [生成流水线 (Steps)](#57-生成流水线-steps)
   - 5.8 [LLM 服务](#58-llm-服务)
   - 5.9 [图片生成服务](#59-图片生成服务)
   - 5.10 [图片提示词构建器](#510-图片提示词构建器)
   - 5.11 [PDF 导出服务](#511-pdf-导出服务)
6. [前端详解](#6-前端详解)
   - 6.1 [状态管理 (Zustand Store)](#61-状态管理-zustand-store)
   - 6.2 [API 客户端](#62-api-客户端)
   - 6.3 [组件树](#63-组件树)
7. [生成流水线全流程](#7-生成流水线全流程)
8. [SSE 事件协议](#8-sse-事件协议)
9. [数据库 Schema](#9-数据库-schema)
10. [配置说明 (环境变量)](#10-配置说明-环境变量)
11. [本地运行](#11-本地运行)
12. [关键设计决策](#12-关键设计决策)

---

## 1. 项目概述

**Storybook Agent** 是一个 AI 驱动的儿童绘本自动生成系统。用户只需输入一个故事主题，系统就会通过以下步骤逐步生成完整绘本：

1. **故事大纲** — LLM 生成标题、摘要、主题、风格、页数等元数据
2. **角色设计** — 详细描述每个角色的外形、服装、性格关键词
3. **分页叙事** — 为每一页生成旁白文字和场景描述
4. **图片提示词** — 纯函数将场景 + 角色 → 图片生成提示词
5. **图片生成** — 调用 OpenAI 或 MiniMax 生成每页插图
6. **PDF 导出** — 封面 + 内容页打包成 PDF

每个步骤完成后，用户可以**预览 → 编辑 → 继续**或**重新生成**，实现完全可控的交互式创作流程。

---

## 2. 技术栈

| 层次 | 技术 |
|------|------|
| **后端框架** | FastAPI (Python 3.12) |
| **异步数据库** | SQLAlchemy (async) + AsyncPG + PostgreSQL |
| **LLM 调用** | OpenAI SDK（兼容任意 OpenAI 协议代理） |
| **图片生成** | OpenAI DALL-E / MiniMax 图片 API |
| **JSON 容错** | json-repair |
| **图片处理** | Pillow |
| **PDF 生成** | ReportLab |
| **前端框架** | React 18 + TypeScript + Vite |
| **状态管理** | Zustand |
| **样式** | TailwindCSS |
| **流式通信** | Server-Sent Events (SSE) |

---

## 3. 架构总览

```
┌─────────────────────────────────────────────────┐
│                   Browser (React)                │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐ │
│  │  Settings  │  │  Chat UI   │  │ Edit Panel │ │
│  └────────────┘  └─────┬──────┘  └────────────┘ │
│                        │ SSE / REST              │
└────────────────────────┼────────────────────────┘
                         │
┌────────────────────────▼────────────────────────┐
│               FastAPI Backend (:8000)            │
│  ┌──────────┐  ┌──────────┐  ┌──────────────┐  │
│  │  Routes  │→ │  Steps   │→ │   Services   │  │
│  │ /api/*   │  │ Pipeline │  │ llm / image  │  │
│  └──────────┘  └──────────┘  │ / pdf / etc. │  │
│                               └──────────────┘  │
│  ┌──────────────────────────────────────────┐   │
│  │         Repository (SQL)                 │   │
│  └─────────────────┬────────────────────────┘   │
└────────────────────┼────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────┐
│            PostgreSQL (sessions + messages)      │
└─────────────────────────────────────────────────┘
```

---

## 4. 目录结构

```
storybook-agent/
├── backend/
│   ├── app/
│   │   ├── main.py               # FastAPI 入口，lifespan，CORS，静态文件
│   │   ├── config.py             # 所有环境变量（Pydantic Settings）
│   │   ├── db.py                 # 异步引擎 + DDL schema
│   │   ├── schemas.py            # Pydantic 数据模型（Story / Character / Page ...）
│   │   ├── routes.py             # HTTP 路由（create / step / edit / pdf ...）
│   │   ├── repository.py         # SQL 数据访问层
│   │   ├── steps.py              # 流水线编排（5 个步骤的异步生成器）
│   │   └── services/
│   │       ├── llm.py            # LLM 调用 + 结构化 JSON 提取
│   │       ├── image.py          # OpenAI / MiniMax 图片生成
│   │       ├── prompt_builder.py # 图片提示词合成（纯函数）
│   │       ├── provider_settings.py # Provider 配置优先级解析
│   │       ├── prompts.py        # 系统 Prompt + 用户 Prompt 模板
│   │       └── pdf.py            # ReportLab PDF 导出
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── App.tsx               # 根布局，URL hash 同步
│   │   ├── types.ts              # TypeScript 接口（与后端 schema 对应）
│   │   ├── api.ts                # HTTP / SSE 客户端函数
│   │   ├── store.ts              # Zustand 会话状态
│   │   ├── settingsStore.ts      # localStorage 持久化设置
│   │   └── components/
│   │       ├── ChatHeader.tsx    # 顶部标题栏 + 设置 / PDF 按钮
│   │       ├── SettingsPanel.tsx # API 配置面板（可折叠）
│   │       ├── ChatMessages.tsx  # 消息列表 + 流式气泡
│   │       ├── MessageBubble.tsx # 单条消息渲染（故事卡 / 角色卡 / 页面预览）
│   │       ├── EditPanel.tsx     # 各步骤的编辑表单
│   │       ├── ActionBar.tsx     # 继续 / 编辑 / 重新生成 按钮
│   │       └── ChatInput.tsx     # 主题输入框
│   ├── vite.config.ts            # Vite + 代理配置
│   └── tsconfig.json
└── README.md
```

---

## 5. 后端详解

### 5.1 启动入口

**文件：** `backend/app/main.py`

```python
@asynccontextmanager
async def lifespan(app):
    await init_db()    # 建表（幂等）
    yield
    await close_db()   # 清理连接池

app = FastAPI(lifespan=lifespan)
app.add_middleware(CORSMiddleware, ...)
app.mount("/static", StaticFiles(directory=GENERATED_DIR))
```

- 使用 lifespan 钩子做资源初始化 / 清理
- `/static` 挂载本地图片目录，供前端直接访问生成图片
- 健康检查：`GET /healthz`

---

### 5.2 配置管理

**文件：** `backend/app/config.py`

所有配置通过环境变量注入，使用 Pydantic `BaseSettings` 管理：

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `OPENAI_TEXT_API_KEY` | — | 文本 LLM API Key（必填） |
| `OPENAI_TEXT_BASE_URL` | `https://api.openai.com/v1` | 文本 LLM Base URL |
| `OPENAI_TEXT_MODEL` | `gpt-4o-mini` | 文本 LLM 模型名 |
| `IMAGE_PROVIDER` | `auto` | `auto` / `openai` / `minimax` |
| `IMAGE_API_KEY` | — | 图片 API Key |
| `IMAGE_BASE_URL` | — | 图片 API Base URL |
| `IMAGE_MODEL` | — | 图片模型名 |
| `IMAGE_SIZE` | `1024x1536` | 图片尺寸 |
| `POSTGRES_HOST` | `localhost` | 数据库主机 |
| `POSTGRES_PORT` | `5432` | 数据库端口 |
| `POSTGRES_USER` | `postgres` | 数据库用户 |
| `POSTGRES_PASSWORD` | `postgres` | 数据库密码 |
| `POSTGRES_DB` | `storybook` | 数据库名 |
| `PG_AUTO_CREATE` | `true` | 数据库不存在时自动创建 |
| `GENERATED_DIR` | `./generated` | 生成图片保存目录 |
| `CORS_ORIGINS` | `http://localhost:5173` | 允许的跨域来源 |

---

### 5.3 数据库层

**文件：** `backend/app/db.py`

- 使用 SQLAlchemy 异步引擎 + asyncpg 驱动
- `init_db()` 会执行 `CREATE TABLE IF NOT EXISTS`（幂等）
- `PG_AUTO_CREATE=true` 时，若数据库不存在会自动 `CREATE DATABASE`

**表结构：**

```
sessions   — 会话主表（一次绘本生成 = 一个 session）
messages   — 聊天消息表（记录每步的输入输出）
```

---

### 5.4 数据模型 (Schemas)

**文件：** `backend/app/schemas.py`

核心 Pydantic 模型及其字段：

**Story（故事元数据）**
```
title (≤20字), subtitle, summary (80-150字), theme
target_age, mood, art_style, total_pages (4-12), moral_takeaway
```

**Character（角色）**
```
id (kebab-case), name, role (main/supporting/antagonist/mentor/sidekick)
appearance: { species, age, hair, eyes, skin, glasses, features }
clothing: { top, bottom, footwear, accessories, main_color }
personality: string[]
visual_keywords: string[]
```

**Page（单页）**
```
page_number, narration
scene: { location, time_of_day, weather, mood, action,
         characters[], camera_shot, lighting }
image_prompt, image_url
```

**Session（会话）**
```
id, theme, current_step, status
settings: { text: TextProviderSettings, image: ImageProviderSettings }
story, characters, pages, last_error, messages
```

**容错处理：** 所有字段都使用 `BeforeValidator` 包装，能处理 LLM 输出中的 null 值、类型错误和缺失字段。

---

### 5.5 HTTP 路由

**文件：** `backend/app/routes.py`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/sessions` | 创建会话（传入 theme + 可选 settings） |
| `GET` | `/api/sessions/{id}` | 获取会话（含消息列表） |
| `POST` | `/api/sessions/{id}/step` | **执行当前步骤**（SSE 流式响应） |
| `POST` | `/api/sessions/{id}/edit` | 编辑当前步骤结果 |
| `POST` | `/api/sessions/{id}/regenerate` | 回退并重新生成上一步 |
| `GET` | `/api/sessions/{id}/pdf` | 导出 PDF |
| `POST` | `/api/test/text` | 测试文本 API 连通性 |
| `POST` | `/api/test/image` | 测试图片 API（生成红苹果测试图） |

---

### 5.6 数据访问层 (Repository)

**文件：** `backend/app/repository.py`

基于原生 SQL（非 ORM）实现，主要函数：

- `create_session(theme, settings)` — 初始化会话行
- `get_session_by_id(id, with_messages)` — 查询会话
- `update_session_state(**kwargs)` — 部分更新（UNSET 哨兵值跳过）
- `add_message(session_id, role, kind, content)` — 追加消息记录
- `list_messages(session_id)` — 按 session 查消息

---

### 5.7 生成流水线 (Steps)

**文件：** `backend/app/steps.py`

流水线是一个**异步生成器**，通过 SSE 向前端推送事件：

```
run_pipeline(session_id)
├── _run_story()      → 结构化 JSON → 更新 session.story
├── _run_characters() → 结构化 JSON → 更新 session.characters
├── _run_pages()      → 逐页生成（2次重试，失败用占位符）→ session.pages
├── _run_prompts()    → 纯函数合成提示词 → session.pages[*].image_prompt
└── _run_images()     → 调用图片 API → session.pages[*].image_url
```

每步完成后：
1. 保存结构化结果到 session JSONB 字段
2. 向 messages 表追加 assistant 消息
3. 将 `current_step` 推进到下一步，`status` 设为 `awaiting_review`

---

### 5.8 LLM 服务

**文件：** `backend/app/services/llm.py`

**两个核心函数：**

**`stream_text()`** — 流式文本生成，返回 token 异步生成器

**`call_structured()`** — 结构化 JSON 提取，具备完整的鲁棒性：

```
LLM 输出 → 提取 JSON 子串 → json.loads()
         → 失败则 json-repair 修复 → Pydantic 验证
         → 验证失败则附带错误描述重试（最多 3 次）
         → 返回 (parsed_object, raw_text)
```

`_extract_json()` — 智能 JSON 子串提取：处理 Markdown 代码块、嵌套括号匹配。

> 不使用 `response_format=json_schema` 或 tool calling，保持与各类 OpenAI 协议代理（MiniMax、自托管等）的最大兼容性。

---

### 5.9 图片生成服务

**文件：** `backend/app/services/image.py`

支持两种 Provider：

**OpenAI 协议** (`_generate_bytes_openai`)
- 使用 OpenAI SDK `images.generate()`
- 支持 `b64_json` 或 `url` 响应格式

**MiniMax 协议** (`_generate_bytes_minimax`)
- 直接 HTTP POST，自动将尺寸转换为 aspect_ratio：
  - `1024x1024` → `1:1`
  - `1024x1536` → `2:3`
  - `1536x1024` → `3:2`

**主要函数：**
- `generate_image(prompt, ...)` — 生成 → 持久化 → 返回 `/static/xxx.png` URL
- `persist_image(data)` — 保存 PNG 到磁盘
- `generate_image_bytes(prompt, ...)` — 仅生成字节，不保存

---

### 5.10 图片提示词构建器

**文件：** `backend/app/services/prompt_builder.py`

纯函数，将以下信息合成为单一图片提示词：

```
场景中出现的角色外形描述（appearance + clothing）
+ 场景描述（location, time_of_day, weather, action, camera_shot, lighting）
+ 全局风格 token（儿童绘本插画风格关键词）
+ story.art_style + story.mood
+ 避免词（negative prompt）
```

---

### 5.11 PDF 导出服务

**文件：** `backend/app/services/pdf.py`

使用 ReportLab 生成 A4 PDF：
- **封面页**：标题、副标题、主题、适读年龄
- **内容页**：每页插图 + 旁白文字
- **字体支持**：优先 PingFang / STHeiti / WQY（CJK），降级到 Helvetica

---

## 6. 前端详解

### 6.1 状态管理 (Zustand Store)

**文件：** `frontend/src/store.ts`

单一会话状态树：

| 状态 | 类型 | 说明 |
|------|------|------|
| `session` | `Session \| null` | 当前会话完整数据 |
| `streaming` | `StreamingBubble \| null` | SSE 流式气泡（步骤执行中） |
| `streamingLogs` | `string[]` | 执行进度日志 |
| `running` | `boolean` | 步骤是否正在执行 |

**主要 Actions：**
- `create(theme)` — 创建会话并种入初始消息
- `load(id)` — 从 URL hash 恢复会话
- `runNextStep()` — 执行当前步骤（管理 SSE 流）
- `edit(data)` — 提交步骤编辑结果
- `regenerate()` — 回退 + 重新生成

---

### 6.2 API 客户端

**文件：** `frontend/src/api.ts`

**SSE 解析**（`runStep()`）：
```
EventSource → 按 \n\n 分割 → 提取 data: 行 → JSON 解析 → StepEvent
```

StepEvent Union 类型：`start | token | log | data | done | error`

---

### 6.3 组件树

```
App.tsx
├── ChatHeader          — 顶栏：主题标题 + 设置按钮 + PDF 导出
├── SettingsPanel       — 可折叠 API 配置（文本 + 图片 Provider）
├── ChatMessages        — 消息列表
│   ├── MessageBubble   — 单条消息（故事卡 / 角色卡 / 页面预览 / 错误）
│   ├── StreamingBubble — SSE 流式气泡（token 流 + 进度日志）
│   └── ActionBar       — 继续 / 编辑 / 重新生成 按钮
├── EditPanel           — 步骤编辑表单（Story / Characters / Pages）
└── ChatInput           — 主题输入框（初始状态）
```

**SettingsPanel** 支持：
- 文本 Provider：Base URL / API Key / 模型（含预设选项）
- 图片 Provider：Provider 类型 / Base URL / API Key / 模型 / 尺寸
- 一键测试连通性

**EditPanel** 支持：
- Story：文本字段直接编辑
- Characters：可重复的角色卡（外形 + 服装分区）
- Pages：表格内联编辑
- JSON 模式切换（高级用户）

---

## 7. 生成流水线全流程

```
用户输入主题
     │
     ▼
┌──────────┐   LLM (结构化)   ┌─────────────────────────────────┐
│  Step 1  │ ──────────────→ │ Story: 标题 / 摘要 / 风格 / 页数  │
│  故事大纲 │                  └─────────────────────────────────┘
└──────────┘
     │ 用户预览 / 编辑 / 继续
     ▼
┌──────────┐   LLM (结构化)   ┌──────────────────────────────────────┐
│  Step 2  │ ──────────────→ │ Characters: 外形 / 服装 / 性格关键词  │
│  角色设计 │                  └──────────────────────────────────────┘
└──────────┘
     │ 用户预览 / 编辑 / 继续
     ▼
┌──────────┐   LLM (逐页)    ┌──────────────────────────────────────┐
│  Step 3  │ ──────────────→ │ Pages: 旁白 + 场景描述（含连续性）    │
│  分页叙事 │   带重试逻辑     └──────────────────────────────────────┘
└──────────┘
     │ 用户预览 / 编辑 / 继续
     ▼
┌──────────┐   纯函数         ┌──────────────────────────────────────┐
│  Step 4  │ ──────────────→ │ image_prompt: 角色 + 场景 + 风格合成  │
│  提示词   │                  └──────────────────────────────────────┘
└──────────┘
     │
     ▼
┌──────────┐   Image API     ┌──────────────────────────────────────┐
│  Step 5  │ ──────────────→ │ image_url: /static/xxx.png           │
│  图片生成 │   OpenAI/MiniMax └──────────────────────────────────────┘
└──────────┘
     │ 用户查看完成绘本
     ▼
┌──────────┐
│  导出 PDF │ 封面 + 内容页（图片 + 文字）
└──────────┘
```

---

## 8. SSE 事件协议

前端通过 `POST /api/sessions/{id}/step` 建立 SSE 连接，接收以下事件：

```json
// 步骤开始
{"type": "start", "step": "story"}

// LLM token 流
{"type": "token", "text": "从前有一只"}

// 进度日志
{"type": "log", "text": "✅ 故事大纲生成完毕"}

// 结构化数据（逐条推送）
{"type": "data", "key": "story", "value": {...}}
{"type": "data", "key": "page", "value": {...}, "index": 3}

// 步骤完成
{"type": "done", "step": "story", "next": "characters"}

// 错误终止
{"type": "error", "message": "API 调用失败：..."}
```

---

## 9. 数据库 Schema

```sql
CREATE TABLE sessions (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    theme        TEXT,
    current_step TEXT,   -- story | characters | pages | prompts | images | done
    status       TEXT,   -- pending | awaiting_review | running | done | error
    settings     JSONB,  -- { text: {...}, image: {...} }
    story        JSONB,  -- Story 对象
    characters   JSONB,  -- Character[] 数组
    pages        JSONB,  -- Page[] 数组
    last_error   TEXT,
    created_at   TIMESTAMPTZ DEFAULT now(),
    updated_at   TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE messages (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID REFERENCES sessions(id) ON DELETE CASCADE,
    role       TEXT,   -- system | user | assistant
    kind       TEXT,   -- theme | story | characters | pages | prompts | images | note | error | edit | review
    content    JSONB,  -- { text: string, data?: any }
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX messages_session_idx ON messages(session_id, created_at);
```

---

## 10. 配置说明 (环境变量)

在 `backend/.env` 中配置（参考 `.env.example`）：

```bash
# 文本 LLM（必填）
OPENAI_TEXT_API_KEY=sk-xxx
OPENAI_TEXT_BASE_URL=https://api.openai.com/v1
OPENAI_TEXT_MODEL=gpt-4o-mini

# 图片生成（可选，不填则使用文本 LLM 的配置）
IMAGE_PROVIDER=auto          # auto | openai | minimax
IMAGE_API_KEY=
IMAGE_BASE_URL=
IMAGE_MODEL=
IMAGE_SIZE=1024x1536         # 推荐竖版绘本比例

# PostgreSQL
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=storybook
PG_AUTO_CREATE=true          # 自动建库

# 其他
GENERATED_DIR=./generated    # 图片保存目录
CORS_ORIGINS=http://localhost:5173
```

**Provider 优先级（高 → 低）：**
1. 前端 SettingsPanel 中填写的覆盖值（存于 localStorage，随会话传递）
2. 后端 `.env` 环境变量
3. 代码默认值

---

## 11. 本地运行

### 后端

```bash
cd backend

# 创建虚拟环境
python3.12 -m venv .venv
source .venv/bin/activate

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env，至少填写 OPENAI_TEXT_API_KEY

# 启动（开发模式，热重载）
uvicorn app.main:app --reload --port 8000
```

### 前端

```bash
cd frontend

npm install
npm run dev
# 访问 http://localhost:5173
# /api 和 /static 请求自动代理到 :8000
```

### 构建生产版本

```bash
# 前端构建
cd frontend && npm run build

# 后端将 frontend/dist 作为静态文件服务（可选）
```

---

## 12. 关键设计决策

### 不使用 JSON Schema 强制输出
不依赖 `response_format=json_schema` 或 tool calling，改用 Prompt + 客户端解析。原因：最大化兼容各类 OpenAI 协议代理（MiniMax、Ollama、自托管模型等）。

### JSONB 存储而非关系表
`story` / `characters` / `pages` 存为 PostgreSQL JSONB，而非独立关系表。原因：产品迭代阶段 schema 频繁变动，JSONB 可以无 migration 灵活扩展字段。

### 逐页 LLM 调用
每页独立调用 LLM 生成，而非一次生成所有页面。原因：
- 可传入前页旁白保持叙事连续性
- 单页失败不影响其他页（含重试 + 占位符降级）
- SSE 可逐页推送进度

### 用户可控的流水线
每步完成后进入 `awaiting_review` 状态，用户必须主动点击"继续"才进入下一步。原因：LLM 输出不可 100% 信任，用户随时可编辑或重新生成，保证创作可控性。

### 前端覆盖 API 配置
SettingsPanel 中的 API Key / Base URL / 模型可在前端覆盖，存于 localStorage，随 API 请求传入后端。原因：支持多用户使用自己的 API Key，无需修改后端配置。

---

*本文档由 Claude Code 生成，基于代码静态分析，描述截至 2026-05-19 的代码状态。*
