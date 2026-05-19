/**
 * 聊天消息列表：
 * - 已落库的消息走 session.messages
 * - 还在流式生成中，显示 streaming 临时气泡
 * - 最后一条 assistant 气泡（已落库）后面挂「继续 / 编辑 / 重新生成」按钮
 */
import { useEffect, useRef } from "react";
import { useChatStore, STEP_LABEL, previousStep } from "../store";
import type { Message, StepName } from "../types";
import { MessageBubble } from "./MessageBubble";
import { ActionBar } from "./ActionBar";

export function ChatMessages() {
  const session = useChatStore((s) => s.session);
  const streaming = useChatStore((s) => s.streaming);
  const streamingLogs = useChatStore((s) => s.streamingLogs);
  const running = useChatStore((s) => s.running);

  const containerRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    containerRef.current?.scrollTo({
      top: containerRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [session?.messages.length, streaming?.text, streamingLogs.length]);

  if (!session) {
    return (
      <div className="flex flex-1 items-center justify-center p-6 text-center text-ink/50">
        <div>
          <div className="text-4xl">📖</div>
          <p className="mt-3">输入一个绘本主题开始 ——</p>
          <p className="mt-1 text-xs">系统会一步步生成 Story / Characters / Pages / Image Prompts / Images</p>
          <p className="mt-1 text-xs">每一步完成后，你可以审查、编辑或直接继续</p>
        </div>
      </div>
    );
  }

  // 找到最后一条 assistant 消息，决定要不要显示 ActionBar
  const lastAssistant = [...session.messages].reverse().find((m) => m.role === "assistant");
  const justCompleted: StepName | null = previousStep(session.current_step);
  const showActionBar =
    !running &&
    !streaming &&
    session.status === "awaiting_review" &&
    lastAssistant &&
    justCompleted !== null;

  return (
    <div
      ref={containerRef}
      className="scrollbar-thin flex-1 overflow-y-auto px-4 py-6"
    >
      <div className="flex flex-col gap-4">
        {session.messages.map((m) => (
          <MessageBubble key={m.id} message={m} />
        ))}

        {streaming && (
          <StreamingBubble
            step={streaming.step}
            text={streaming.text}
            pending={streaming.pending}
            logs={streamingLogs}
          />
        )}

        {showActionBar && lastAssistant && justCompleted && (
          <ActionBar
            justCompleted={justCompleted}
            session={session}
            lastAssistant={lastAssistant}
          />
        )}
      </div>
    </div>
  );
}

function StreamingBubble({
  step,
  text,
  pending,
  logs,
}: {
  step: StepName;
  text: string;
  pending: boolean;
  logs: string[];
}) {
  return (
    <div className="self-start">
      <RoleLabel role="assistant" />
      <div className="rounded-2xl rounded-tl-sm bg-white px-4 py-3 shadow-sm">
        <div className="text-[11px] font-semibold uppercase tracking-wide text-accent">
          ▸ {STEP_LABEL[step]}
        </div>
        {text && (
          <pre className={`mt-2 whitespace-pre-wrap break-words font-mono text-xs text-ink/70 ${pending ? "cursor-blink" : ""}`}>
            {text}
          </pre>
        )}
        {logs.length > 0 && (
          <div className="mt-3 space-y-1 border-t border-ink/5 pt-2 text-[11px] text-ink/60">
            {logs.map((l, i) => (
              <div key={i} className="font-mono">{l}</div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function RoleLabel({ role }: { role: Message["role"] }) {
  const map = {
    user: { icon: "🧑", color: "text-ink/60" },
    assistant: { icon: "🤖", color: "text-ink/60" },
    system: { icon: "⚙️", color: "text-ink/40" },
  } as const;
  const m = map[role];
  return (
    <div className={`mb-1 flex items-center gap-1 text-xs ${m.color}`}>
      <span>{m.icon}</span>
      <span>{role}</span>
    </div>
  );
}
