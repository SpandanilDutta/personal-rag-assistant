import React, { useRef, useState } from "react";
import { Spinner } from "../../../component/ui/loading/Spinner.jsx";
import { MarkdownRenderer } from "../../../component/ui/markdown/MarkdownRenderer.jsx";
import { useTheme } from "../../../context/ThemeContext.jsx";
import { CitationChip } from "../../citations/components/CitationChip.jsx";
import { isUserMessage } from "../utils/messageHelpers.js";

const INTENT_LABELS = {
  document_grounded: "From Docs",
  code_understanding: "Code Analysis",
  technical_knowledge: "General Knowledge",
  out_of_scope: "Out of Scope",
};

const STARTER_PROMPTS = [
  {
    title: "Code Architecture",
    prompt: "Explain the architecture and key responsibilities of my uploaded code.",
  },
  {
    title: "Summarize PDF",
    prompt: "Summarize the key takeaways and action items from my uploaded document.",
  },
  {
    title: "Compare Approaches",
    prompt: "Compare Redis distributed locking vs database pessimistic locking in tabular form.",
  },
  {
    title: "Debug & Review",
    prompt: "Review my uploaded code for edge cases, bugs, and potential improvements.",
  },
];

function CopyAnswerButton({ content }) {
  const { isDark } = useTheme();
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(content || "");
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // ignore clipboard errors
    }
  }

  return (
    <button
      type="button"
      onClick={handleCopy}
      className={`px-2 py-1 rounded-lg text-[11px] border flex items-center gap-1 cursor-pointer transition ${
        isDark
          ? "border-white/[0.08] text-zinc-400 hover:text-[#ECECF1] hover:bg-white/[0.05]"
          : "border-[#E7E5E4] text-zinc-500 hover:text-[#18181B] hover:bg-stone-100"
      }`}
    >
      <span>{copied ? "✓ Copied!" : "Copy Answer"}</span>
    </button>
  );
}

export function MessageThread({
  activeChatId,
  messages,
  busy = false,
  onSelectCitation,
  onSelectStarter,
}) {
  const { isDark } = useTheme();
  const scrollContainerRef = useRef(null);
  const bottomRef = useRef(null);
  const [showScrollBtn, setShowScrollBtn] = useState(false);

  // Never force auto-scroll; track scroll position for the floating ↓ button
  function handleScroll() {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    setShowScrollBtn(distanceFromBottom > 120);
  }

  function scrollToBottom() {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }

  return (
    <div className="flex-1 relative min-h-0 flex flex-col">
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto px-4 py-6"
      >
        <div className="max-w-3xl mx-auto space-y-6 pb-8">
          {!activeChatId && (
            <div className="py-24 text-center text-zinc-500 text-sm">
              Click "+ New Chat" in the sidebar to start.
            </div>
          )}

          {/* Welcome Hero (Empty Chat State) */}
          {activeChatId && messages.length === 0 && !busy && (
            <div className="py-12 flex flex-col items-center text-center space-y-6">
              <div className="w-12 h-12 rounded-2xl bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center shadow-[0_0_24px_rgba(16,185,129,0.2)]">
                <svg
                  width="22"
                  height="22"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  className="text-emerald-500"
                >
                  <path d="M12 2L15 8.5L22 9.3L17 14L18.2 21L12 17.6L5.8 21L7 14L2 9.3L9 8.5L12 2Z" />
                </svg>
              </div>
              <div className="space-y-1.5">
                <h2
                  className={`text-xl font-semibold tracking-tight ${
                    isDark ? "text-[#ECECF1]" : "text-[#18181B]"
                  }`}
                >
                  What are we building or researching today?
                </h2>
                <p className="text-xs text-zinc-500">
                  Upload PDFs, source code, or photos in the sidebar—or ask any technical question.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full max-w-xl text-left">
                {STARTER_PROMPTS.map((item) => (
                  <button
                    key={item.title}
                    type="button"
                    onClick={() => onSelectStarter?.(item.prompt)}
                    className={`p-3.5 rounded-xl border text-left cursor-pointer transition ${
                      isDark
                        ? "bg-[#1A1C20] border-white/[0.08] hover:border-emerald-500/50 hover:bg-white/[0.04]"
                        : "bg-white border-[#E7E5E4] hover:border-emerald-500/60 hover:bg-stone-50 shadow-2xs"
                    }`}
                  >
                    <div
                      className={`text-xs font-semibold mb-1 ${
                        isDark ? "text-emerald-400" : "text-emerald-700"
                      }`}
                    >
                      {item.title}
                    </div>
                    <div className="text-xs text-zinc-500 line-clamp-2">{item.prompt}</div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) =>
            isUserMessage(m) ? (
              <div key={m.id} className="flex justify-end">
                <div
                  className={`max-w-[85%] rounded-2xl border px-4 py-2.5 text-sm ${
                    isDark
                      ? "bg-[#1A1C20] border-white/[0.1] text-[#ECECF1]"
                      : "bg-emerald-600 border-emerald-600 text-white shadow-xs"
                  }`}
                >
                  <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>
                  {m.pasted_code && (
                    <pre className="mt-2 p-2.5 rounded-xl bg-[#0d0f12] border border-white/[0.08] text-xs overflow-x-auto text-zinc-200 font-mono">
                      {m.pasted_code}
                    </pre>
                  )}
                </div>
              </div>
            ) : (
              <article
                key={m.id}
                className={`w-full space-y-2.5 pb-6 border-b ${
                  isDark ? "border-white/[0.06]" : "border-[#E7E5E4]"
                }`}
              >
                <div className="flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
                  <span className="w-5 h-5 rounded-md bg-emerald-500/15 border border-emerald-500/30 text-emerald-500 flex items-center justify-center text-[10px] font-bold">
                    AI
                  </span>
                  {m.intent && (
                    <span
                      className={`px-2 py-0.5 rounded-full border ${
                        isDark
                          ? "bg-white/[0.04] border-white/[0.08] text-zinc-300"
                          : "bg-stone-100 border-[#E7E5E4] text-zinc-700"
                      }`}
                    >
                      {INTENT_LABELS[m.intent] || m.intent}
                    </span>
                  )}
                  {m.provider_used && (
                    <span
                      className={`px-2 py-0.5 rounded-full border ${
                        isDark
                          ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/25"
                          : "bg-emerald-50 text-emerald-700 border-emerald-200"
                      }`}
                    >
                      {m.provider_used}
                    </span>
                  )}
                  {m.usage && m.usage.total_tokens > 0 && (
                    <span
                      className={`px-2 py-0.5 rounded-full border ${
                        isDark
                          ? "bg-white/[0.04] border-white/[0.08] text-zinc-400"
                          : "bg-stone-100 border-[#E7E5E4] text-zinc-600"
                      }`}
                    >
                      {m.usage.total_tokens} tokens
                    </span>
                  )}
                  {m.cache_hit && (
                    <span
                      className={`px-2 py-0.5 rounded-full border ${
                        isDark
                          ? "bg-amber-500/10 text-amber-300 border-amber-500/25"
                          : "bg-amber-50 text-amber-700 border-amber-200"
                      }`}
                    >
                      Cache Hit
                    </span>
                  )}
                </div>

                {m.content ? (
                  <MarkdownRenderer content={m.content} />
                ) : (
                  m.isStreaming && <Spinner label="Thinking..." />
                )}

                {m.isStreaming && m.content && (
                  <span className="inline-block w-2 h-4 bg-emerald-500 animate-pulse align-middle ml-1" />
                )}

                {!m.isStreaming && m.content && (
                  <div className="pt-1 flex items-center gap-2">
                    <CopyAnswerButton content={m.content} />
                  </div>
                )}

                {m.citations && m.citations.length > 0 && (
                  <div className="pt-2 space-y-1.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                      Sources
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {m.citations.map((cit, idx) => (
                        <CitationChip
                          key={cit.chunk_id}
                          citation={cit}
                          index={idx}
                          onClick={onSelectCitation}
                        />
                      ))}
                    </div>
                  </div>
                )}

                {m.web_sources && m.web_sources.length > 0 && (
                  <div className="pt-2 space-y-1.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                      Web Sources
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {m.web_sources.map((ws, idx) => {
                        let domain = ws.url;
                        try {
                          domain = new URL(ws.url).hostname.replace(/^www\./, "");
                        } catch {
                          // keep raw url
                        }
                        return (
                          <a
                            key={`${ws.url}-${idx}`}
                            href={ws.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className={`p-2.5 rounded-xl border text-left transition block ${
                              isDark
                                ? "bg-[#1A1C20] border-white/[0.08] hover:border-emerald-500/50"
                                : "bg-white border-[#E7E5E4] hover:border-emerald-500/60"
                            }`}
                          >
                            <div className="text-xs font-medium truncate">{ws.title}</div>
                            <div className="text-[11px] text-emerald-500 truncate mt-0.5">
                              {domain}
                            </div>
                          </a>
                        );
                      })}
                    </div>
                  </div>
                )}
              </article>
            )
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      {/* Non-obstructive floating circular ↓ button anchored above composer */}
      {showScrollBtn && messages.length > 0 && (
        <div className="pointer-events-none absolute bottom-3 inset-x-0 flex justify-center z-10">
          <button
            type="button"
            onClick={scrollToBottom}
            title="Scroll to bottom"
            className={`pointer-events-auto w-9 h-9 rounded-full border shadow-lg flex items-center justify-center cursor-pointer transition ${
              isDark
                ? "bg-[#1A1C20]/95 border-white/[0.12] text-[#ECECF1] hover:bg-emerald-600 hover:border-emerald-500"
                : "bg-white/95 border-[#E7E5E4] text-[#18181B] hover:bg-emerald-600 hover:text-white"
            }`}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
              <line x1="12" y1="5" x2="12" y2="19" />
              <polyline points="19 12 12 19 5 12" />
            </svg>
          </button>
        </div>
      )}
    </div>
  );
}
