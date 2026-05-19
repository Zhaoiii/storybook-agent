import { useState } from "react";
import { useChatStore } from "../store";
import { useSettingsStore } from "../settingsStore";
import { exportPdf } from "../api";

/** 顶栏：标题 + 设置 + 新建会话 + PDF 导出 */
export function ChatHeader() {
  const session = useChatStore((s) => s.session);
  const togglePanel = useSettingsStore((s) => s.togglePanel);
  const panelOpen = useSettingsStore((s) => s.panelOpen);
  const [exporting, setExporting] = useState(false);

  const filled = settingsBadgeCount();

  async function handlePdf() {
    if (!session) return;
    try {
      setExporting(true);
      const blob = await exportPdf(session.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `storybook-${session.id.slice(0, 8)}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      alert("PDF 失败：" + (e?.message ?? e));
    } finally {
      setExporting(false);
    }
  }

  const canPdf = !!session?.pages?.length && !!session?.story;
  const sessionDone = session?.current_step === "done" || session?.status === "done";

  return (
    <header className="border-b border-ink/10 bg-white/80 backdrop-blur">
      <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
        <div className="flex items-baseline gap-2">
          <h1 className="text-lg font-bold tracking-tight">AI 绘本 Agent</h1>
          <span className="text-xs text-ink/40">
            Theme → Story → Characters → Pages → Prompts → Images → PDF
          </span>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => location.hash = ""}
            className="rounded-md border border-ink/15 px-3 py-1.5 text-xs text-ink/70 hover:border-accent hover:text-accent"
            title="新建对话"
          >
            ＋ 新建
          </button>
          <button
            onClick={() => togglePanel()}
            className="inline-flex items-center gap-2 rounded-md border border-ink/15 px-3 py-1.5 text-xs text-ink/70 hover:border-accent hover:text-accent"
          >
            <span>⚙ 模型设置</span>
            {filled > 0 && (
              <span className="rounded-full bg-accent/15 px-2 py-0.5 text-[10px] font-semibold text-accent">
                {filled}
              </span>
            )}
            <span className="text-[10px] text-ink/40">{panelOpen ? "▾" : "▸"}</span>
          </button>
          <button
            onClick={handlePdf}
            disabled={!canPdf || exporting}
            className="rounded-md bg-ink px-3 py-1.5 text-xs font-semibold text-paper transition hover:bg-accent disabled:opacity-40"
            title={sessionDone ? "下载 PDF" : "完成所有步骤后可下载"}
          >
            {exporting ? "⏳ 导出中…" : "📕 下载 PDF"}
          </button>
        </div>
      </div>
    </header>
  );
}

function settingsBadgeCount(): number {
  const s = useSettingsStore.getState();
  return [
    s.text.apiKey,
    s.text.baseURL,
    s.text.model,
    s.image.provider,
    s.image.apiKey,
    s.image.baseURL,
    s.image.model,
    s.image.size,
  ].filter(Boolean).length;
}
