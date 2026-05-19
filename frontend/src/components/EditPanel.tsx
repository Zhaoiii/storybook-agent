/**
 * 编辑面板。按 step 类型给不同的编辑界面：
 * - story        : 用 form 编辑 title/summary/totalPages 等
 * - characters   : 每个角色一行 textarea (JSON) 编辑 + 增删
 * - pages/prompts/images : 每页编辑 narration / scene / prompt
 *
 * 简化策略：高级用户走「JSON 模式」整体编辑，普通用户走「字段模式」编辑常用字段。
 */
import { useState } from "react";
import type { Character, Page, Story, StepName } from "../types";
import { useChatStore } from "../store";

export function EditPanel({
  step,
  initial,
  onCancel,
  onSaved,
}: {
  step: StepName;
  initial: any;
  onCancel: () => void;
  onSaved: () => void;
}) {
  const [jsonMode, setJsonMode] = useState(false);
  const [jsonText, setJsonText] = useState(() =>
    JSON.stringify(initial, null, 2),
  );
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // form 状态：根据 step 类型存不同结构
  const [story, setStory] = useState<Story | null>(
    step === "story" ? (initial as Story) : null,
  );
  const [characters, setCharacters] = useState<Character[]>(
    step === "characters" ? (initial as Character[]) ?? [] : [],
  );
  const [pages, setPages] = useState<Page[]>(
    ["pages", "prompts", "images"].includes(step)
      ? (initial as Page[]) ?? []
      : [],
  );

  const edit = useChatStore((s) => s.edit);

  async function save() {
    setBusy(true);
    setErr(null);
    try {
      let payload: any;
      if (jsonMode) {
        payload = JSON.parse(jsonText);
      } else if (step === "story") {
        payload = story;
      } else if (step === "characters") {
        payload = { characters };
      } else {
        payload = { pages };
      }
      await edit(payload);
      onSaved();
    } catch (e: any) {
      setErr(e?.message ?? String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="text-xs">
      <div className="mb-3 flex items-center justify-between">
        <div className="font-semibold text-ink">
          编辑：{step}
        </div>
        <label className="flex items-center gap-1 text-[11px] text-ink/60">
          <input
            type="checkbox"
            checked={jsonMode}
            onChange={(e) => setJsonMode(e.target.checked)}
          />
          JSON 模式
        </label>
      </div>

      {jsonMode ? (
        <textarea
          value={jsonText}
          onChange={(e) => setJsonText(e.target.value)}
          rows={16}
          className="w-full rounded-md border border-ink/15 bg-paper/40 p-2 font-mono text-[11px] outline-none focus:border-accent"
        />
      ) : step === "story" && story ? (
        <StoryForm story={story} onChange={setStory} />
      ) : step === "characters" ? (
        <CharactersForm chars={characters} onChange={setCharacters} />
      ) : ["pages", "prompts", "images"].includes(step) ? (
        <PagesForm pages={pages} onChange={setPages} step={step} />
      ) : (
        <div>不支持编辑该步骤</div>
      )}

      {err && (
        <div className="mt-2 break-words rounded bg-red-50 p-2 text-[11px] text-red-600">
          {err}
        </div>
      )}

      <div className="mt-3 flex gap-2">
        <button
          onClick={save}
          disabled={busy}
          className="rounded-md bg-ink px-3 py-1.5 text-xs font-semibold text-paper hover:bg-accent disabled:opacity-40"
        >
          {busy ? "保存中…" : "💾 保存"}
        </button>
        <button
          onClick={onCancel}
          className="text-[11px] text-ink/50 hover:text-ink"
        >
          取消
        </button>
      </div>
    </div>
  );
}

/* ---------------- Story form ---------------- */

function StoryForm({
  story,
  onChange,
}: {
  story: Story;
  onChange: (s: Story) => void;
}) {
  const set = <K extends keyof Story>(k: K, v: Story[K]) =>
    onChange({ ...story, [k]: v });

  return (
    <div className="grid grid-cols-2 gap-2">
      <Field label="title" full>
        <input
          value={story.title}
          onChange={(e) => set("title", e.target.value)}
          className={inputCls}
        />
      </Field>
      <Field label="subtitle" full>
        <input
          value={story.subtitle ?? ""}
          onChange={(e) => set("subtitle", e.target.value)}
          className={inputCls}
        />
      </Field>
      <Field label="summary" full>
        <textarea
          value={story.summary}
          rows={3}
          onChange={(e) => set("summary", e.target.value)}
          className={inputCls + " font-normal"}
        />
      </Field>
      <Field label="theme">
        <input value={story.theme} onChange={(e) => set("theme", e.target.value)} className={inputCls} />
      </Field>
      <Field label="targetAge">
        <input value={story.targetAge} onChange={(e) => set("targetAge", e.target.value)} className={inputCls} />
      </Field>
      <Field label="mood">
        <input value={story.mood} onChange={(e) => set("mood", e.target.value)} className={inputCls} />
      </Field>
      <Field label="artStyle">
        <input value={story.artStyle} onChange={(e) => set("artStyle", e.target.value)} className={inputCls} />
      </Field>
      <Field label="totalPages">
        <input
          type="number"
          min={4}
          max={12}
          value={story.totalPages}
          onChange={(e) => set("totalPages", parseInt(e.target.value || "0", 10))}
          className={inputCls}
        />
      </Field>
      <Field label="moralTakeaway" full>
        <input value={story.moralTakeaway} onChange={(e) => set("moralTakeaway", e.target.value)} className={inputCls} />
      </Field>
    </div>
  );
}

/* ---------------- Characters form ---------------- */

function CharactersForm({
  chars,
  onChange,
}: {
  chars: Character[];
  onChange: (cs: Character[]) => void;
}) {
  function updateAt(i: number, patch: Partial<Character>) {
    onChange(chars.map((c, idx) => (idx === i ? { ...c, ...patch } : c)));
  }
  return (
    <div className="space-y-3">
      {chars.map((c, i) => (
        <div key={i} className="rounded border border-ink/10 bg-paper/40 p-2">
          <div className="grid grid-cols-2 gap-2">
            <Field label="id">
              <input value={c.id} onChange={(e) => updateAt(i, { id: e.target.value })} className={inputCls} />
            </Field>
            <Field label="name">
              <input value={c.name} onChange={(e) => updateAt(i, { name: e.target.value })} className={inputCls} />
            </Field>
            <Field label="role">
              <select value={c.role} onChange={(e) => updateAt(i, { role: e.target.value as any })} className={inputCls}>
                {["main", "supporting", "antagonist", "mentor", "sidekick"].map((r) => (
                  <option key={r} value={r}>{r}</option>
                ))}
              </select>
            </Field>
            <Field label="species">
              <input
                value={c.appearance.species}
                onChange={(e) => updateAt(i, { appearance: { ...c.appearance, species: e.target.value } })}
                className={inputCls}
              />
            </Field>
            <Field label="oneLiner" full>
              <input value={c.oneLiner} onChange={(e) => updateAt(i, { oneLiner: e.target.value })} className={inputCls} />
            </Field>
            <Field label="hairColor / Style">
              <input
                value={`${c.appearance.hairColor} ${c.appearance.hairStyle}`.trim()}
                onChange={(e) => {
                  const [hc, ...rest] = e.target.value.split(/\s+/);
                  updateAt(i, {
                    appearance: { ...c.appearance, hairColor: hc ?? "", hairStyle: rest.join(" ") },
                  });
                }}
                className={inputCls}
              />
            </Field>
            <Field label="mainColor">
              <input
                value={c.clothing.mainColor}
                onChange={(e) => updateAt(i, { clothing: { ...c.clothing, mainColor: e.target.value } })}
                className={inputCls}
              />
            </Field>
          </div>
        </div>
      ))}
      <div className="text-[11px] text-ink/40">
        高级编辑：切换 JSON 模式可改更多字段。
      </div>
    </div>
  );
}

/* ---------------- Pages form ---------------- */

function PagesForm({
  pages,
  onChange,
  step,
}: {
  pages: Page[];
  onChange: (ps: Page[]) => void;
  step: StepName;
}) {
  function updateAt(i: number, patch: Partial<Page>) {
    onChange(pages.map((p, idx) => (idx === i ? { ...p, ...patch } : p)));
  }
  return (
    <div className="space-y-3">
      {pages.map((p, i) => (
        <div key={i} className="rounded border border-ink/10 bg-paper/40 p-2">
          <div className="text-[11px] text-ink/50">Page {p.pageNumber}</div>
          <Field label="narration" full>
            <textarea
              value={p.narration}
              rows={2}
              onChange={(e) => updateAt(i, { narration: e.target.value })}
              className={inputCls}
            />
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="location">
              <input
                value={p.scene.location}
                onChange={(e) => updateAt(i, { scene: { ...p.scene, location: e.target.value } })}
                className={inputCls}
              />
            </Field>
            <Field label="mood">
              <input
                value={p.scene.mood}
                onChange={(e) => updateAt(i, { scene: { ...p.scene, mood: e.target.value } })}
                className={inputCls}
              />
            </Field>
            <Field label="action" full>
              <input
                value={p.scene.action}
                onChange={(e) => updateAt(i, { scene: { ...p.scene, action: e.target.value } })}
                className={inputCls}
              />
            </Field>
          </div>
          {step === "prompts" && (
            <Field label="imagePrompt" full>
              <textarea
                value={p.imagePrompt ?? ""}
                rows={2}
                onChange={(e) => updateAt(i, { imagePrompt: e.target.value })}
                className={inputCls + " font-mono text-[10px]"}
              />
            </Field>
          )}
        </div>
      ))}
    </div>
  );
}

/* ---------------- 小组件 ---------------- */

const inputCls =
  "mt-1 w-full rounded border border-ink/15 bg-white px-2 py-1 text-[11px] outline-none focus:border-accent";

function Field({
  label,
  children,
  full,
}: {
  label: string;
  children: React.ReactNode;
  full?: boolean;
}) {
  return (
    <div className={full ? "col-span-2" : ""}>
      <label className="text-[10px] uppercase tracking-wider text-ink/40">{label}</label>
      {children}
    </div>
  );
}
