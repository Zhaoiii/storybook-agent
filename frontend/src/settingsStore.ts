/**
 * Settings store —— provider 设置（API key / model / baseURL / provider）。
 * 持久化到 localStorage。
 */
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import type { ImageProviderSettings, ProviderSettings, TextProviderSettings } from "./types";

interface TextForm {
  baseURL: string;
  apiKey: string;
  model: string;
}
interface ImageForm extends TextForm {
  provider: "" | "auto" | "openai" | "minimax";
  size: "" | "1024x1024" | "1024x1536" | "1536x1024" | "auto";
}

interface State {
  text: TextForm;
  image: ImageForm;
  panelOpen: boolean;
  setText: (p: Partial<TextForm>) => void;
  setImage: (p: Partial<ImageForm>) => void;
  togglePanel: (v?: boolean) => void;
  reset: () => void;
}

const emptyText: TextForm = { baseURL: "", apiKey: "", model: "" };
const emptyImage: ImageForm = {
  provider: "",
  baseURL: "",
  apiKey: "",
  model: "",
  size: "",
};

export const useSettingsStore = create<State>()(
  persist(
    (set) => ({
      text: emptyText,
      image: emptyImage,
      panelOpen: false,
      setText: (p) => set((s) => ({ text: { ...s.text, ...p } })),
      setImage: (p) => set((s) => ({ image: { ...s.image, ...p } })),
      togglePanel: (v) => set((s) => ({ panelOpen: v ?? !s.panelOpen })),
      reset: () => set({ text: emptyText, image: emptyImage }),
    }),
    {
      name: "storybook-agent.settings.v2",
      storage: createJSONStorage(() => localStorage),
      partialize: (s) => ({ text: s.text, image: s.image }),
    },
  ),
);

/** 把 form 数据转成后端期望的 ProviderSettings（去空字段） */
export function toProviderSettings(s: {
  text: TextForm;
  image: ImageForm;
}): ProviderSettings | undefined {
  const text = compact(s.text) as TextProviderSettings;
  const image = compact(s.image) as ImageProviderSettings;
  const out: ProviderSettings = {};
  if (Object.keys(text).length) out.text = text;
  if (Object.keys(image).length) out.image = image;
  return Object.keys(out).length ? out : undefined;
}

function compact(obj: object): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(obj)) {
    if (typeof v === "string" && v.trim() !== "") out[k] = v.trim();
  }
  return out;
}
