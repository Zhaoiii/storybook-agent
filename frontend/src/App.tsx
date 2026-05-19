/**
 * App —— 经典 AI 对话布局：
 *   左侧：消息流（含流式气泡 + review/edit 按钮）
 *   右上：模型设置入口 / PDF 导出
 *   底部：输入框（仅初次输入主题用；之后变成「继续 / 重新生成」操作区）
 */
import { useEffect, useRef } from "react";
import { ChatHeader } from "./components/ChatHeader";
import { ChatMessages } from "./components/ChatMessages";
import { ChatInput } from "./components/ChatInput";
import { SettingsPanel } from "./components/SettingsPanel";
import { useChatStore } from "./store";

export default function App() {
  const session = useChatStore((s) => s.session);
  const load = useChatStore((s) => s.load);
  const inited = useRef(false);

  // 启动时尝试从 URL hash 还原 session
  useEffect(() => {
    if (inited.current) return;
    inited.current = true;
    const hash = window.location.hash.replace(/^#\/?/, "");
    if (hash) load(hash).catch(() => {});
  }, [load]);

  // session 变化同步 hash
  useEffect(() => {
    if (session?.id) {
      window.location.hash = session.id;
    }
  }, [session?.id]);

  return (
    <div className="flex h-full flex-col bg-paper">
      <ChatHeader />
      <SettingsPanel />
      <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col overflow-hidden">
        <ChatMessages />
        <ChatInput />
      </div>
    </div>
  );
}
