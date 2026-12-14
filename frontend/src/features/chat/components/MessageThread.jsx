import React, { useEffect, useRef } from "react";
import { MarkdownRenderer } from "../../../component/ui/markdown/MarkdownRenderer.jsx";
import { Spinner } from "../../../component/ui/loading/Spinner.jsx";
import { CitationChip } from "../../citations/components/CitationChip.jsx";
import { isUserMessage } from "../utils/messageHelpers.js";

const INTENT_LABELS = {
  document_grounded: "From Docs",
  code_understanding: "Code Analysis",
  technical_knowledge: "General Knowledge",
  out_of_scope: "Out of Scope",
};

export function MessageThread({ activeChatId, messages, busy = false, onSelectCitation }) {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, busy]);

  return (
    <div className="flex-1 overflow-y-auto px-4 py-6">
      <div className="max-w-3xl mx-auto space-y-6">
        {!activeChatId && (
          <div className="py-24 text-center text-slate-500 text-sm">
            Click "+ New Chat" in the sidebar to start.
          </div>
        )}
        {activeChatId && messages.length === 0 && !busy && (
          <div className="py-24 text-center text-slate-500 text-sm">
            Upload documents or code to this chat, then ask a question below.
          </div>
        )}

        {messages.map((m) =>
          isUserMessage(m) ? (
            <div key={m.id} className="flex justify-end">
              <div className="max-w-[85%] rounded-2xl bg-indigo-950/70 border border-indigo-800/60 px-4 py-2.5 text-sm text-slate-100">
                <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>
                {m.pasted_code && (
                  <pre className="mt-2 p-2.5 rounded-lg bg-slate-950 border border-slate-800 text-xs overflow-x-auto text-slate-300 font-mono">
                    {m.pasted_code}
                  </pre>
                )}
              </div>
            </div>
          ) : (
            <article key={m.id} className="w-full space-y-2 pb-4 border-b border-slate-900">
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                <span className="font-semibold uppercase tracking-wider text-slate-300">
                  Assistant
                </span>
                {m.intent && (
                  <span className="px-2 py-0.5 rounded-full bg-slate-900 border border-slate-800 text-slate-300">
                    {INTENT_LABELS[m.intent] || m.intent}
                  </span>
                )}
                {m.provider_used && (
                  <span className="px-2 py-0.5 rounded-full bg-emerald-950/70 text-emerald-300 border border-emerald-800/60">
                    {m.provider_used}
                  </span>
                )}
                {m.cache_hit && (
                  <span className="px-2 py-0.5 rounded-full bg-amber-950/70 text-amber-300 border border-amber-800/60">
                    Cache Hit
                  </span>
                )}
              </div>

              <MarkdownRenderer content={m.content} />

              {m.citations && m.citations.length > 0 && (
                <div className="pt-2 flex flex-wrap gap-1.5">
                  {m.citations.map((cit) => (
                    <CitationChip key={cit.chunk_id} citation={cit} onClick={onSelectCitation} />
                  ))}
                </div>
              )}
            </article>
          )
        )}

        {busy && (
          <div className="py-2 flex items-center gap-2 text-slate-400">
            <Spinner label="Thinking..." />
          </div>
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
