/**
 * 底部输入条：
 * - 没有 session：作为「主题输入框」，提交后创建 session 并自动启动第一步
 * - 有 session 但 done：显示「已完成」提示 + 新建按钮
 * - 有 session 但 awaiting_review：隐藏（让 ActionBar 接管）
 * - 有 session 正在运行：禁用，显示运行提示
 */
import { useState } from "react";
import { useChatStore } from "../store";
import { useSettingsStore, toProviderSettings } from "../settingsStore";
import { createSession } from "../api";

const EXAMPLES = [
  "森林里勇敢的小狐狸第一次过夜",
  "一只发明音乐的小水母",
  "图书馆里悄悄复活的恐龙",
  "学会说『不』的小绵羊",
];

export function ChatInput() {
  const session = useChatStore((s) => s.session);
  const runNextStep = useChatStore((s) => s.runNextStep);
  const setSession = useChatStore((s) => s.setSession);
  const text = useSettingsStore((s) => s.text);
  const image = useSettingsStore((s) => s.image);
  const running = useChatStore((s) => s.running);
  const [theme, setTheme] = useState("");
  const [creating, setCreating] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function start() {
    if (!theme.trim()) return;
    setCreating(true);
    setErr(null);
    try {
      const settings = toProviderSettings({ text, image });
      const s = await createSession(theme.trim(), settings);
      setSession(s);
      // 自动启动第一步
      await runNextStep();
    } catch (e: any) {
      setErr(e?.message ?? String(e));
    } finally {
      setCreating(false);
    }
  }

  // 没有 session：输入框
  if (!session) {
    return (
      <div className="border-t border-ink/10 bg-white/80 p-4">
        <textarea
          value={theme}
          onChange={(e) => setTheme(e.target.value)}
          rows={2}
          placeholder="比如：一只害怕打雷的小兔子，在风暴夜里找到了朋友"
          className="w-full resize-none rounded-md border border-ink/15 bg-paper/40 p-3 text-sm outline-none focus:border-accent"
          disabled={creating}
        />
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
          {EXAMPLES.map((e) => (
            <button
              key={e}
              onClick={() => setTheme(e)}
              disabled={creating}
              className="rounded-full border border-ink/15 px-2.5 py-0.5 text-ink/60 hover:border-accent hover:text-accent disabled:opacity-40"
            >
              {e}
            </button>
          ))}
          <div className="flex-1" />
          <button
            onClick={start}
            disabled={creating || !theme.trim()}
            className="rounded-md bg-ink px-4 py-2 text-sm font-semibold text-paper hover:bg-accent disabled:opacity-40"
          >
            {creating ? "✨ 启动中…" : "✨ 开始生成"}
          </button>
        </div>
        {err && (
          <div className="mt-2 break-words rounded bg-red-50 p-2 text-xs text-red-600">
            {err}
          </div>
        )}
      </div>
    );
  }

  // 有 session：按状态显示提示
  if (session.status === "done" || session.current_step === "done") {
    return (
      <div className="border-t border-ink/10 bg-white/80 px-4 py-3 text-xs text-ink/60">
        ✅ 全部步骤已完成。可在顶部下载 PDF，或点 ＋新建 开始下一本绘本。
      </div>
    );
  }

  if (running) {
    return (
      <div className="border-t border-ink/10 bg-white/80 px-4 py-3 text-xs text-ink/60">
        ⏳ 正在生成中… (步骤：<span className="font-semibold">{session.current_step}</span>)
      </div>
    );
  }

  if (session.status === "error") {
    return (
      <div className="border-t border-ink/10 bg-red-50 px-4 py-3 text-xs">
        <div className="text-red-600">❌ 上一步出错：{session.last_error}</div>
        <button
          onClick={() => runNextStep()}
          className="mt-2 rounded-md bg-ink px-3 py-1.5 font-semibold text-paper hover:bg-accent"
        >
          ▶ 重试
        </button>
      </div>
    );
  }

  // awaiting_review：交给 ActionBar，本组件不渲染
  return null;
}
