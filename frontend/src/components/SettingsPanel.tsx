/**
 * 顶部下拉的设置面板：文本 / 图片各一块，含测试联通按钮。
 */
import { useState } from "react";
import { useSettingsStore, toProviderSettings } from "../settingsStore";
import { testImage, testText } from "../api";

const TEXT_MODELS = ["gpt-4o-mini", "gpt-4o", "gpt-4.1", "gpt-4.1-mini", "o4-mini"];
const IMAGE_MODELS_BY_PROVIDER: Record<string, string[]> = {
  openai: ["gpt-image-1", "dall-e-3"],
  minimax: ["image-01"],
  auto: ["gpt-image-1", "dall-e-3", "image-01"],
  "": ["gpt-image-1", "dall-e-3", "image-01"],
};
const SIZES = ["1024x1024", "1024x1536", "1536x1024", "auto"] as const;
const PROVIDERS = [
  { value: "", label: "(auto / env)" },
  { value: "auto", label: "Auto (按 baseURL 推断)" },
  { value: "openai", label: "OpenAI 兼容" },
  { value: "minimax", label: "MiniMax" },
] as const;

export function SettingsPanel() {
  const open = useSettingsStore((s) => s.panelOpen);
  if (!open) return null;
  return (
    <section className="border-b border-ink/10 bg-white/95 px-4 py-4">
      <div className="mx-auto grid max-w-5xl gap-5 md:grid-cols-2">
        <TextBlock />
        <ImageBlock />
      </div>
    </section>
  );
}

function TextBlock() {
  const text = useSettingsStore((s) => s.text);
  const setText = useSettingsStore((s) => s.setText);
  return (
    <div>
      <Header>📝 文本模型（Story / Characters / Pages）</Header>
      <Field label="Base URL">
        <input
          value={text.baseURL}
          placeholder="留空使用 OPENAI_TEXT_BASE_URL"
          onChange={(e) => setText({ baseURL: e.target.value })}
          className={inputCls}
        />
      </Field>
      <Secret
        label="API Key"
        value={text.apiKey}
        placeholder="留空使用 OPENAI_TEXT_API_KEY"
        onChange={(v) => setText({ apiKey: v })}
      />
      <Datalist
        label="Model"
        value={text.model}
        presets={TEXT_MODELS}
        placeholder="留空使用 OPENAI_TEXT_MODEL"
        onChange={(v) => setText({ model: v })}
      />
      <TestBtn kind="text" />
    </div>
  );
}

function ImageBlock() {
  const image = useSettingsStore((s) => s.image);
  const setImage = useSettingsStore((s) => s.setImage);
  const provider = image.provider || "auto";
  const isMinimax = provider === "minimax";
  const presets = IMAGE_MODELS_BY_PROVIDER[provider] ?? [];

  return (
    <div>
      <Header>🎨 图片模型</Header>
      <Field label="Provider">
        <select
          value={image.provider}
          onChange={(e) => setImage({ provider: e.target.value as typeof image.provider })}
          className={inputCls}
        >
          {PROVIDERS.map((p) => (
            <option key={p.value} value={p.value}>{p.label}</option>
          ))}
        </select>
      </Field>
      <p className="mt-1 text-[10px] text-ink/40">
        {isMinimax
          ? "MiniMax：POST /v1/image_generation；aspect_ratio + base64。"
          : provider === "openai"
            ? "OpenAI：POST /v1/images/generations。"
            : "Auto：含 minimax 关键词的 baseURL / image-0x 模型走 MiniMax。"}
      </p>
      <Field label="Base URL">
        <input
          value={image.baseURL}
          placeholder={isMinimax ? "默认 https://api.minimaxi.com/v1（填整段 endpoint 也行）" : "留空跟随文本"}
          onChange={(e) => setImage({ baseURL: e.target.value })}
          className={inputCls}
        />
      </Field>
      <Secret
        label="API Key"
        value={image.apiKey}
        placeholder={isMinimax ? "MiniMax API Key（必填）" : "留空跟随文本"}
        onChange={(v) => setImage({ apiKey: v })}
      />
      <Datalist
        label="Model"
        value={image.model}
        presets={presets}
        placeholder={isMinimax ? "默认 image-01" : "留空使用 OPENAI_IMAGE_MODEL"}
        onChange={(v) => setImage({ model: v })}
      />
      <Field label={isMinimax ? "Aspect Ratio（自 size 映射）" : "Size"}>
        <select
          value={image.size}
          onChange={(e) => setImage({ size: e.target.value as typeof image.size })}
          className={inputCls}
        >
          <option value="">(env 默认)</option>
          {SIZES.map((s) => (
            <option key={s} value={s}>
              {s}{isMinimax ? ` → ${aspect(s)}` : ""}
            </option>
          ))}
        </select>
      </Field>
      <TestBtn kind="image" />
    </div>
  );
}

function TestBtn({ kind }: { kind: "text" | "image" }) {
  const text = useSettingsStore((s) => s.text);
  const image = useSettingsStore((s) => s.image);
  const [busy, setBusy] = useState(false);
  const [r, setR] = useState<any>(null);

  async function run() {
    setBusy(true);
    setR(null);
    try {
      const settings = toProviderSettings({ text, image });
      const fn = kind === "text" ? testText : testImage;
      setR(await fn(settings));
    } catch (e: any) {
      setR({ ok: false, message: e?.message ?? String(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-4 border-t border-ink/10 pt-3">
      <button
        onClick={run}
        disabled={busy}
        className="rounded-md border border-ink/20 px-3 py-1 text-[11px] font-semibold text-ink hover:border-accent hover:text-accent disabled:opacity-50"
      >
        {busy ? "⏳ 测试中…" : kind === "text" ? "🧪 测试文本联通" : "🧪 测试图片联通"}
      </button>
      {r && (
        <div className="mt-2 rounded bg-ink/5 p-2 text-[11px]">
          <div className={r.ok ? "text-green-600" : "text-red-500"}>
            {r.ok ? `✓ ${r.message}` : `✗ ${r.message}`}
          </div>
          <div className="mt-1 grid grid-cols-[auto_1fr] gap-x-2 text-ink/60 font-mono">
            {r.provider && (<><span>provider</span><span>{r.provider}</span></>)}
            {r.model && (<><span>model</span><span>{r.model}</span></>)}
            {r.base_url && (<><span>baseURL</span><span className="break-all">{r.base_url}</span></>)}
          </div>
          {kind === "text" && r.sample && (
            <div className="mt-1 font-mono text-ink/70">↪ {r.sample}</div>
          )}
          {kind === "image" && r.url && (
            <img src={r.url} alt="test" className="mt-2 h-24 w-24 rounded border border-ink/10 object-cover" />
          )}
        </div>
      )}
    </div>
  );
}

function aspect(s: string): string {
  return ({ "1024x1024": "1:1", "1536x1024": "3:2", "1024x1536": "2:3", auto: "1:1" } as any)[s] ?? "1:1";
}

const inputCls =
  "mt-1 w-full rounded border border-ink/15 bg-paper/40 px-2 py-1 text-xs outline-none focus:border-accent";

function Header({ children }: { children: React.ReactNode }) {
  return (
    <h3 className="mb-2 text-xs font-semibold text-ink/80">{children}</h3>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="mt-3">
      <label className="block text-[11px] font-medium text-ink/60">{label}</label>
      {children}
    </div>
  );
}

function Secret({
  label, value, placeholder, onChange,
}: { label: string; value: string; placeholder?: string; onChange: (v: string) => void }) {
  const [show, setShow] = useState(false);
  return (
    <div className="mt-3">
      <div className="flex items-center justify-between">
        <label className="text-[11px] font-medium text-ink/60">{label}</label>
        <button onClick={() => setShow((s) => !s)} className="text-[10px] text-ink/40 hover:text-ink/70">
          {show ? "隐藏" : "显示"}
        </button>
      </div>
      <input
        type={show ? "text" : "password"}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className={inputCls + " font-mono"}
        autoComplete="off"
      />
    </div>
  );
}

function Datalist({
  label, value, presets, placeholder, onChange,
}: { label: string; value: string; presets: string[]; placeholder?: string; onChange: (v: string) => void }) {
  return (
    <div className="mt-3">
      <label className="block text-[11px] font-medium text-ink/60">{label}</label>
      <input
        list={`preset-${label}`}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className={inputCls}
      />
      <datalist id={`preset-${label}`}>
        {presets.map((p) => (<option key={p} value={p} />))}
      </datalist>
    </div>
  );
}
