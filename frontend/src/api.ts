/**
 * 后端 API 客户端。
 * - 普通请求用 fetch
 * - SSE 步骤流不用 EventSource（不能 POST），自己读 ReadableStream 解析 data: 行
 */
import type { Message, ProviderSettings, Session, StepEvent } from "./types";

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const txt = await res.text().catch(() => "");
    throw new Error(`HTTP ${res.status}: ${txt || res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export async function createSession(
  theme: string,
  settings?: ProviderSettings,
): Promise<Session> {
  return json(
    await fetch("/api/sessions", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ theme, settings }),
    }),
  );
}

export async function getSession(id: string): Promise<Session> {
  return json(await fetch(`/api/sessions/${id}`));
}

export async function editCurrentStep(id: string, data: any): Promise<Session> {
  return json(
    await fetch(`/api/sessions/${id}/edit`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ data }),
    }),
  );
}

export async function regenerateStep(
  id: string,
): Promise<{ ok: boolean; current_step: string }> {
  return json(
    await fetch(`/api/sessions/${id}/regenerate`, { method: "POST" }),
  );
}

export async function exportPdf(id: string): Promise<Blob> {
  const res = await fetch(`/api/sessions/${id}/pdf`);
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
  return res.blob();
}

/** 测试连通 */
export async function testText(settings?: ProviderSettings) {
  return json<{
    ok: boolean;
    message: string;
    model?: string;
    base_url?: string;
    sample?: string;
  }>(
    await fetch("/api/test/text", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ settings }),
    }),
  );
}

export async function testImage(settings?: ProviderSettings) {
  return json<{
    ok: boolean;
    message: string;
    provider?: string;
    model?: string;
    base_url?: string;
    url?: string;
  }>(
    await fetch("/api/test/image", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ settings }),
    }),
  );
}

/**
 * 跑当前 step：POST + SSE 流。
 * 用法：
 *   for await (const ev of runStep(id, abortController.signal)) { ... }
 */
export async function* runStep(
  sessionId: string,
  signal?: AbortSignal,
): AsyncGenerator<StepEvent> {
  const res = await fetch(`/api/sessions/${sessionId}/step`, {
    method: "POST",
    signal,
  });
  if (!res.body) throw new Error("no response body");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });

      // 用 \n\n 拆 SSE event
      let idx: number;
      while ((idx = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, idx).trim();
        buf = buf.slice(idx + 2);
        if (!chunk) continue;
        // 每个 chunk 可能有多行，但我们只用 data: 开头的
        const line = chunk
          .split("\n")
          .filter((l) => l.startsWith("data:"))
          .map((l) => l.slice(5).trim())
          .join("");
        if (!line) continue;
        try {
          yield JSON.parse(line) as StepEvent;
        } catch {
          // ignore broken json frame
        }
      }
    }
  } finally {
    try {
      reader.releaseLock();
    } catch {}
  }
}

export type { Session, Message };
