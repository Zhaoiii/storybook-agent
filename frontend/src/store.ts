/**
 * Chat store —— 单 session 的对话状态。
 *
 * 与后端的关系：
 * - 后端是真相之源（数据库），每次 reload 都从 /api/sessions/{id} 拉
 * - 前端 store 只是用来在 SSE 流式过程中拼接「正在生成中」的临时气泡 + 触发渲染
 * - 每个 step 跑完，会再次 GET session 同步完整状态
 */
import { create } from "zustand";
import * as api from "./api";
import type { Message, Session, StepEvent, StepName } from "./types";

/** 流式期间的临时气泡 */
interface StreamingBubble {
  step: StepName;
  text: string;
  /** 当前步骤还没出 done 事件 */
  pending: boolean;
}

interface State {
  session: Session | null;
  /** 流式期间，最新的 assistant 气泡（还没落库前用这个显示）。done 后清空。 */
  streaming: StreamingBubble | null;
  /** 步骤进度日志（log 事件），跟随 streaming 一起展示 */
  streamingLogs: string[];
  /** 是否正在跑 step */
  running: boolean;

  // actions
  create: (theme: string) => Promise<string>;
  load: (id: string) => Promise<void>;
  runNextStep: () => Promise<void>;
  edit: (data: any) => Promise<void>;
  regenerate: () => Promise<void>;
  setSession: (s: Session) => void;
}

export const useChatStore = create<State>((set, get) => ({
  session: null,
  streaming: null,
  streamingLogs: [],
  running: false,

  setSession: (s) => set({ session: s }),

  async create(theme) {
    const s = await api.createSession(theme);
    set({
      session: s,
      streaming: null,
      streamingLogs: [],
      running: false,
    });
    return s.id;
  },

  async load(id) {
    const s = await api.getSession(id);
    set({ session: s, streaming: null, streamingLogs: [], running: false });
  },

  async runNextStep() {
    const s = get().session;
    if (!s || get().running) return;

    const step = s.current_step;
    if (step === "done") return;

    set({
      running: true,
      streaming: { step, text: "", pending: true },
      streamingLogs: [],
    });

    try {
      for await (const ev of api.runStep(s.id)) {
        applyEvent(set, get, ev);
        if (ev.type === "done" || ev.type === "error") break;
      }
    } finally {
      // 步骤完成（成功或失败）后，重新从后端拉一次最新 session，
      // 同步消息 + 状态 + 已生成的数据
      try {
        const fresh = await api.getSession(s.id);
        set({ session: fresh, streaming: null, streamingLogs: [], running: false });
      } catch {
        set({ running: false });
      }
    }
  },

  async edit(data) {
    const s = get().session;
    if (!s) return;
    const fresh = await api.editCurrentStep(s.id, data);
    set({ session: fresh });
  },

  async regenerate() {
    const s = get().session;
    if (!s) return;
    await api.regenerateStep(s.id);
    // regenerate 把 current_step 退一步，跑一遍
    const fresh = await api.getSession(s.id);
    set({ session: fresh });
    await get().runNextStep();
  },
}));

/** 把 SSE 事件应用到 store */
function applyEvent(
  set: (p: Partial<State> | ((s: State) => Partial<State>)) => void,
  get: () => State,
  ev: StepEvent,
) {
  if (ev.type === "token") {
    set((s) => {
      if (!s.streaming) return {};
      return {
        streaming: { ...s.streaming, text: s.streaming.text + ev.text },
      };
    });
  } else if (ev.type === "log") {
    set((s) => ({ streamingLogs: [...s.streamingLogs, ev.text] }));
  } else if (ev.type === "data") {
    // data 事件（per-page 增量等）—— 暂不展示，等 step 完成后 reload session 一次性同步
  } else if (ev.type === "done") {
    set((s) => (s.streaming ? { streaming: { ...s.streaming, pending: false } } : {}));
  } else if (ev.type === "error") {
    set((s) => ({
      streamingLogs: [...s.streamingLogs, `❌ ${ev.message}`],
      streaming: s.streaming ? { ...s.streaming, pending: false } : null,
    }));
  }
}

/** label helpers */
export const STEP_LABEL: Record<StepName, string> = {
  story: "生成故事设定",
  characters: "设计角色",
  pages: "分页编剧",
  prompts: "构建图片 Prompt",
  images: "生成图片",
  done: "完成",
};

/** current_step 表示「下一步要做的」，所以「刚生成的」是它的前一步 */
export function previousStep(current: StepName): StepName | null {
  const seq: StepName[] = ["story", "characters", "pages", "prompts", "images", "done"];
  const idx = seq.indexOf(current);
  if (idx <= 0) return null;
  return seq[idx - 1];
}

export type { Session, Message };
