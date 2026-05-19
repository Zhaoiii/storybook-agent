/**
 * 单条消息气泡。按 kind 分支渲染：
 * - theme        : 用户输入的主题
 * - story        : 故事元数据卡片
 * - characters   : 角色卡片网格
 * - pages        : 分页列表（无图）
 * - prompts      : 分页 + image prompt
 * - images       : 分页 + 缩略图
 * - note/error/edit : 纯文本
 */
import type { Character, Message, Page, Story } from "../types";

export function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === "user";
  return (
    <div className={isUser ? "self-end" : "self-start"}>
      <RoleLabel role={message.role} />
      <div
        className={
          "rounded-2xl px-4 py-3 shadow-sm max-w-full " +
          (isUser
            ? "rounded-tr-sm bg-bubbleUser text-white"
            : "rounded-tl-sm bg-white text-ink")
        }
      >
        {message.content.text && (
          <div className="whitespace-pre-wrap text-sm leading-relaxed">
            {message.content.text}
          </div>
        )}
        <KindBody kind={message.kind} data={message.content.data} />
      </div>
    </div>
  );
}

function KindBody({ kind, data }: { kind: Message["kind"]; data: any }) {
  if (data == null) return null;
  switch (kind) {
    case "story":
      return <StoryCard story={data as Story} />;
    case "characters":
      return <CharactersCard chars={(data as Character[]) ?? []} />;
    case "pages":
      return <PagesList pages={(data as Page[]) ?? []} showPrompt={false} showImage={false} />;
    case "prompts":
      return <PagesList pages={(data as Page[]) ?? []} showPrompt={true} showImage={false} />;
    case "images":
      return <PagesList pages={(data as Page[]) ?? []} showPrompt={false} showImage={true} />;
    default:
      return null;
  }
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

/* ---------- 子组件 ---------- */

function StoryCard({ story }: { story: Story }) {
  return (
    <div className="mt-3 rounded-md border border-ink/10 bg-paper/40 p-3 text-sm">
      <div className="text-base font-semibold">{story.title}</div>
      {story.subtitle && <div className="text-xs text-ink/60">{story.subtitle}</div>}
      <p className="mt-2 leading-relaxed text-ink/80">{story.summary}</p>
      <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
        <Meta label="主题" value={story.theme} />
        <Meta label="情绪" value={story.mood} />
        <Meta label="画风" value={story.artStyle} />
        <Meta label="适读" value={story.targetAge} />
        <Meta label="页数" value={String(story.totalPages)} />
        <Meta label="落点" value={story.moralTakeaway} />
      </dl>
    </div>
  );
}

function CharactersCard({ chars }: { chars: Character[] }) {
  return (
    <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
      {chars.map((c) => (
        <div
          key={c.id}
          className="rounded-md border border-ink/10 bg-paper/40 p-3 text-xs"
        >
          <div className="flex items-baseline justify-between">
            <span className="text-sm font-semibold">{c.name}</span>
            <span className="text-[10px] uppercase tracking-wide text-ink/50">
              {c.role}
            </span>
          </div>
          <p className="mt-1 text-ink/70">{c.oneLiner}</p>
          <p className="mt-2 text-[11px] text-ink/60">
            {[c.appearance.species, c.appearance.age].filter(Boolean).join("，")}
          </p>
          <p className="text-[11px] text-ink/60">
            {[c.appearance.hairColor, c.appearance.hairStyle].filter(Boolean).join(" ")}
          </p>
          <p className="text-[11px] text-ink/60">
            主色：{c.clothing.mainColor || "—"}
          </p>
        </div>
      ))}
    </div>
  );
}

function PagesList({
  pages,
  showPrompt,
  showImage,
}: {
  pages: Page[];
  showPrompt: boolean;
  showImage: boolean;
}) {
  return (
    <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
      {pages.map((p) => (
        <article
          key={p.pageNumber}
          className="overflow-hidden rounded-md border border-ink/10 bg-paper/40"
        >
          {showImage && (
            <div className="aspect-[4/3] w-full bg-ink/5">
              {p.imageUrl ? (
                <img
                  src={p.imageUrl}
                  alt={`page ${p.pageNumber}`}
                  className="h-full w-full object-cover"
                />
              ) : (
                <div className="flex h-full w-full items-center justify-center text-[10px] text-ink/40">
                  无图
                </div>
              )}
            </div>
          )}
          <div className="p-2 text-xs">
            <div className="text-[10px] uppercase tracking-wider text-ink/50">
              Page {p.pageNumber}
            </div>
            <p className="mt-1 leading-relaxed text-ink/80">{p.narration}</p>
            <p className="mt-1 text-[10px] text-ink/50">
              📍 {p.scene.location} · {p.scene.mood}
            </p>
            {showPrompt && p.imagePrompt && (
              <details className="mt-2 text-[10px] text-ink/40">
                <summary className="cursor-pointer">image prompt</summary>
                <p className="mt-1 break-words font-mono">{p.imagePrompt}</p>
              </details>
            )}
          </div>
        </article>
      ))}
    </div>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[10px] uppercase tracking-wider text-ink/40">{label}</dt>
      <dd className="text-xs text-ink/80">{value}</dd>
    </div>
  );
}
