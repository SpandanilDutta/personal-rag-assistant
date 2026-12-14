import React from "react";
import { CitationChip } from "../../citations/components/CitationChip.jsx";
import { isUserMessage } from "../utils/messageHelpers.js";

export function MessageThread({ activeChatId, messages, onSelectCitation }) {
  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-4">
      {!activeChatId && (
        <div className="h-full flex items-center justify-center text-slate-500 text-sm">
          Click "+ New Chat" in the sidebar to start.
        </div>
      )}
      {activeChatId && messages.length === 0 && (
        <div className="h-full flex items-center justify-center text-slate-500 text-sm">
          Upload documents or code to this chat, then ask a question below.
        </div>
      )}
      {messages.map((m) => (
        <div
          key={m.id}
          className={`max-w-3xl rounded-xl p-4 ${
            isUserMessage(m)
              ? "ml-auto bg-indigo-950/60 border border-indigo-800/60"
              : "mr-auto bg-slate-900 border border-slate-800"
          }`}
        >
          <div className="flex items-center gap-2 mb-1.5 text-[11px] text-slate-400">
            <span className="font-semibold uppercase">
              {isUserMessage(m) ? "You" : "Assistant"}
            </span>
            {m.intent && (
              <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                {m.intent}
              </span>
            )}
            {m.provider_used && (
              <span className="px-1.5 py-0.5 rounded bg-emerald-950/80 text-emerald-300 border border-emerald-800/60">
                {m.provider_used}
              </span>
            )}
          </div>

          <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
            {m.content}
          </div>

          {m.pasted_code && (
            <pre className="mt-2 p-2.5 rounded bg-slate-950 border border-slate-800 text-xs overflow-x-auto text-slate-300">
              {m.pasted_code}
            </pre>
          )}

          {m.citations && m.citations.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {m.citations.map((cit) => (
                <CitationChip key={cit.chunk_id} citation={cit} onClick={onSelectCitation} />
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
