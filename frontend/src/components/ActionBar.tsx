/**
 * 步骤完成后的操作条：继续 / 编辑 / 重新生成。
 *
 * 编辑：把刚生成的结构化数据展开成可编辑的字段（textarea / JSON），
 *      保存后 POST /edit 覆盖到 DB，再触发下一步。
 */
import { useState } from "react";
import type { Message, Session, StepName } from "../types";
import { useChatStore, STEP_LABEL } from "../store";
import { EditPanel } from "./EditPanel";

export function ActionBar({
  justCompleted,
  session,
  lastAssistant,
}: {
  justCompleted: StepName;
  session: Session;
  lastAssistant: Message;
}) {
  const runNext = useChatStore((s) => s.runNextStep);
  const regenerate = useChatStore((s) => s.regenerate);
  const [editing, setEditing] = useState(false);

  if (editing) {
    return (
      <div className="self-stretch rounded-md border border-accent/30 bg-white p-3 shadow-sm">
        <EditPanel
          step={justCompleted}
          initial={lastAssistant.content.data}
          onCancel={() => setEditing(false)}
          onSaved={() => setEditing(false)}
        />
      </div>
    );
  }

  const isLast = session.current_step === "done";
  return (
    <div className="self-start rounded-md border border-ink/10 bg-white/70 p-3 text-xs">
      <div className="mb-2 text-ink/60">
        刚完成：<span className="font-semibold text-ink">{STEP_LABEL[justCompleted]}</span>
        {isLast ? "（全部完成）" : ""}
      </div>
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => runNext()}
          disabled={isLast}
          className="rounded-md bg-ink px-3 py-1.5 font-semibold text-paper hover:bg-accent disabled:opacity-40"
        >
          {isLast
            ? "✅ 已完成"
            : `▶ 继续：${STEP_LABEL[session.current_step]}`}
        </button>
        <button
          onClick={() => setEditing(true)}
          className="rounded-md border border-ink/20 px-3 py-1.5 font-semibold text-ink hover:border-accent hover:text-accent"
        >
          ✏️ 编辑
        </button>
        <button
          onClick={() => regenerate()}
          className="rounded-md border border-ink/20 px-3 py-1.5 text-ink/70 hover:border-accent hover:text-accent"
          title={`重新生成: ${STEP_LABEL[justCompleted]}`}
        >
          🔄 重新生成
        </button>
      </div>
    </div>
  );
}
