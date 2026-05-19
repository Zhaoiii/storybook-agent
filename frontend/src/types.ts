/**
 * 前端 ↔ 后端 共用的类型。
 * 与 backend/app/schemas.py 中的 Pydantic 模型一一对应。
 *
 * 注意：Pydantic 用 by_alias=True 序列化时输出 camelCase
 * （targetAge / artStyle / totalPages / oneLiner ...），这里采用 camelCase。
 */

export type StepName = "story" | "characters" | "pages" | "prompts" | "images" | "done";
export type SessionStatus = "pending" | "awaiting_review" | "running" | "done" | "error";
export type MessageRole = "system" | "user" | "assistant";
export type MessageKind =
  | "theme"
  | "story"
  | "characters"
  | "pages"
  | "prompts"
  | "images"
  | "note"
  | "error"
  | "edit"
  | "review";

export interface Story {
  title: string;
  subtitle?: string | null;
  summary: string;
  theme: string;
  targetAge: string;
  mood: string;
  artStyle: string;
  totalPages: number;
  moralTakeaway: string;
}

export interface CharacterAppearance {
  species: string;
  age: string;
  hairColor: string;
  hairStyle: string;
  eyeColor: string;
  skinTone: string;
  height: string;
  glasses: boolean;
  distinctiveFeatures: string[];
}

export interface CharacterClothing {
  top: string;
  bottom: string;
  footwear: string;
  accessories: string[];
  mainColor: string;
}

export interface Character {
  id: string;
  name: string;
  role: "main" | "supporting" | "antagonist" | "mentor" | "sidekick";
  oneLiner: string;
  appearance: CharacterAppearance;
  clothing: CharacterClothing;
  personality: string[];
  visualKeywords: string[];
}

export interface Scene {
  location: string;
  timeOfDay: string;
  weather?: string | null;
  mood: string;
  action: string;
  characters: string[];
  cameraShot: string;
  lighting: string;
}

export interface Page {
  pageNumber: number;
  narration: string;
  scene: Scene;
  imagePrompt?: string | null;
  imageUrl?: string | null;
}

export interface TextProviderSettings {
  baseURL?: string;
  apiKey?: string;
  model?: string;
}

export interface ImageProviderSettings {
  provider?: "" | "auto" | "openai" | "minimax";
  baseURL?: string;
  apiKey?: string;
  model?: string;
  size?: "" | "1024x1024" | "1024x1536" | "1536x1024" | "auto";
}

export interface ProviderSettings {
  text?: TextProviderSettings;
  image?: ImageProviderSettings;
}

export interface MessageContent {
  text: string;
  data?: any;
}

export interface Message {
  id: string;
  session_id: string;
  role: MessageRole;
  kind: MessageKind;
  content: MessageContent;
  created_at: string;
}

export interface Session {
  id: string;
  theme: string;
  current_step: StepName;
  status: SessionStatus;
  settings: ProviderSettings;
  story?: Story | null;
  characters?: Character[] | null;
  pages?: Page[] | null;
  last_error?: string | null;
  created_at: string;
  updated_at: string;
  messages: Message[];
}

/** SSE event types — 与 backend/app/steps.py 的事件协议一致 */
export type StepEvent =
  | { type: "start"; step: StepName }
  | { type: "token"; text: string }
  | { type: "log"; text: string }
  | { type: "data"; key: string; value: any; index?: number }
  | { type: "done"; step: StepName; next: StepName }
  | { type: "error"; message: string };
