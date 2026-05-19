# AI 绘本 Agent（Python 后端 + 对话式前端）

> 输入主题 → 一步步生成绘本：Story → Characters → Pages → Image Prompts → Images → PDF
> 每一步都暂停，等你 review / 编辑 / 重新生成 后再继续。

## 架构

```
backend/   FastAPI + SQLAlchemy(async) + asyncpg + OpenAI SDK
frontend/  Vite + React + TypeScript + TailwindCSS + Zustand
db         PostgreSQL（自动创建 storybook_agent 库 + sessions / messages 两张表）
```

### 流式 + 步骤暂停

- 后端用 SSE（Server-Sent Events）一边跑 LLM 一边把 token 推到前端
- 每跑完一步：
  - 把结构化结果存入 `sessions` 表
  - 写一条 assistant message 进 `messages` 表
  - 把 `current_step` 置为「下一步」，`status` 置为 `awaiting_review`
- 前端拉取最新 session 渲染，并显示 **▶ 继续 / ✏️ 编辑 / 🔄 重新生成** 三个按钮
- 用户点编辑 → 字段表单或 JSON 模式都行，保存即覆盖到 DB
- 用户点继续 → 触发 SSE 跑下一步

### 防 LLM 翻车

- 所有结构化 LLM 调用走自研 `call_structured()`，不依赖模型的 tool calling 支持：
  - 强 prompt：只输出合法 JSON，不要解释，不要围栏
  - 提取 JSON 子串 → `json-repair` 修补 → Pydantic 校验
  - 校验失败把错误反馈给模型，最多重试 3 次
- 分页节点：每页单独一次 LLM 调用，单页失败重试 2 次，二次失败用占位页继续
- Pydantic schema 全部用 `BeforeValidator` 处理 `null` / 类型错位

### 图片 Provider

- `openai` / `minimax` 两套协议驱动；`auto` 按 baseURL/model 关键词推断
- MiniMax 的 `size` → `aspect_ratio` 自动映射
- baseURL 支持填整段 endpoint 或只填 base，代码会归一化

## 准备

### 1. 后端

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# 编辑 .env，至少填 OPENAI_TEXT_API_KEY
.venv/bin/uvicorn app.main:app --reload --port 8000
```

启动时会：
1. 连 `PG_HOST` 上的 `postgres` 默认库
2. 若 `PG_DATABASE` (storybook_agent) 不存在 → `CREATE DATABASE`
3. 在新库里建 `sessions` / `messages` 表

### 2. 前端

```bash
cd frontend
npm install
npm run dev
# → http://localhost:5173
```

Vite 已配 `/api` 和 `/static` 代理到 `localhost:8000`，开发时不用关心 CORS。

## 配置覆盖

服务端从 `.env` 读默认值。前端「⚙ 模型设置」面板可在运行时覆盖，存在 localStorage（`storybook-agent.settings.v2`）。

| Env | 默认 | 说明 |
|---|---|---|
| `OPENAI_TEXT_API_KEY` | (必填) | 文本节点 API Key |
| `OPENAI_TEXT_BASE_URL` | OpenAI 官方 | 文本 base URL |
| `OPENAI_TEXT_MODEL` | `gpt-4o-mini` | 文本模型 |
| `OPENAI_IMAGE_PROVIDER` | `auto` | `auto` / `openai` / `minimax` |
| `OPENAI_IMAGE_API_KEY` | fallback 到文本 | 图片单独 Key |
| `OPENAI_IMAGE_BASE_URL` | 按 provider 选默认 | 图片单独 base URL |
| `OPENAI_IMAGE_MODEL` | openai→`gpt-image-1`、minimax→`image-01` | 图片模型 |
| `OPENAI_IMAGE_SIZE` | `1024x1024` | 图片尺寸（minimax 自动映射） |
| `PG_HOST/PORT/USER/PASSWORD/DATABASE` | localhost | Postgres 连接 |
| `PG_AUTO_CREATE` | `true` | 自动 CREATE DATABASE |
| `GENERATED_DIR` | `./generated` | 落盘图片目录 |
| `CORS_ORIGINS` | `http://localhost:5173` | 允许的前端 origin |

## 测试连通

进 ⚙ 模型设置 → 每块底部有「🧪 测试XX联通」按钮：
- 文本：让模型回一个 `pong`
- 图片：生成一张红苹果（成功显示预览图）
- 失败：直接显示 provider/model/baseURL + 完整错误（不再黑盒）

## API 速览

```
POST   /api/sessions                  创建会话 { theme, settings? }
GET    /api/sessions/{id}             查会话（含 messages）
POST   /api/sessions/{id}/step        SSE 流：跑当前 step
POST   /api/sessions/{id}/edit        编辑当前 step 的结果 { data }
POST   /api/sessions/{id}/regenerate  退一步、重做
GET    /api/sessions/{id}/pdf         下载 PDF
POST   /api/test/text                 测试文本 API
POST   /api/test/image                测试图片 API
GET    /static/<file>                 已落盘图片
GET    /healthz
```

SSE 事件协议：
```jsonc
{"type": "start", "step": "story"}
{"type": "token", "text": "..."}                          // 字符流
{"type": "log",   "text": "..."}                          // 进度/日志
{"type": "data",  "key": "page", "value": {...}, "index": 3}
{"type": "done",  "step": "story", "next": "characters"}
{"type": "error", "message": "..."}
```

## 数据库 schema

```
sessions(id, theme, current_step, status, settings, story, characters, pages, last_error, created_at, updated_at)
messages(id, session_id, role, kind, content, created_at)
```

为啥不上 ORM 模型类：story / characters / pages 都是 JSONB 文档，频繁演化，写 Mapped 类反而维护成本高。上层全部 Pydantic 校验，足够安全。

## 当前阶段不做的事情

- 用户认证（单用户）
- 多 session 历史浏览（只能通过 URL hash `#<session-id>` 找回）
- 复杂权限模型
- 图像 Character Reference / IPAdapter（角色一致性靠 prompt builder 重复 character sheet 实现）
