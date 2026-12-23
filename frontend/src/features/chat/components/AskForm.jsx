import React, { useEffect, useRef, useState } from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";

export function AskForm({ busy, uploading = false, onSubmit, onStop, onUploadFiles }) {
  const { isDark } = useTheme();
  const [question, setQuestion] = useState("");
  const [pastedCode, setPastedCode] = useState("");
  const [showCodeInput, setShowCodeInput] = useState(false);
  const [webSearch, setWebSearch] = useState(false);
  const textareaRef = useRef(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [question]);

  async function submitCurrent() {
    if (!question.trim() || busy) return;
    const q = question;
    const code = showCodeInput ? pastedCode : "";
    setQuestion("");
    setPastedCode("");
    await onSubmit(q, code, webSearch);
  }

  function handleSubmit(e) {
    e.preventDefault();
    submitCurrent();
  }

  function handleKeyDown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitCurrent();
    }
  }

  return (
    <form onSubmit={handleSubmit} className="px-4 pb-4 pt-2 shrink-0">
      <div className="max-w-3xl mx-auto space-y-2">
        {showCodeInput && (
          <textarea
            value={pastedCode}
            onChange={(e) => setPastedCode(e.target.value)}
            rows={4}
            placeholder="Paste code snippet here..."
            className={`w-full rounded-xl border p-3 text-xs font-mono focus:outline-none focus:border-emerald-500 ${
              isDark
                ? "bg-[#1A1C20] border-white/[0.1] text-[#ECECF1]"
                : "bg-white border-[#E7E5E4] text-[#18181B]"
            }`}
          />
        )}

        {/* Floating Pill Composer */}
        <div
          className={`rounded-2xl border p-3 transition shadow-lg focus-within:ring-2 focus-within:ring-emerald-500/30 ${
            isDark
              ? "bg-[#1A1C20] border-white/[0.1] focus-within:border-emerald-500/60"
              : "bg-white border-[#E7E5E4] focus-within:border-emerald-500/70"
          }`}
        >
          <textarea
            ref={textareaRef}
            rows={1}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask anything... (Enter to send, Shift+Enter for newline)"
            className={`w-full resize-none bg-transparent text-sm max-h-40 focus:outline-none leading-relaxed ${
              isDark
                ? "text-[#ECECF1] placeholder:text-zinc-500"
                : "text-[#18181B] placeholder:text-zinc-400"
            }`}
          />

          <div className="flex items-center justify-between pt-2 mt-1">
            <div className="flex items-center gap-1.5">
              <input
                ref={fileInputRef}
                type="file"
                multiple
                className="hidden"
                onChange={(e) => {
                  if (e.target.files?.length) {
                    onUploadFiles?.(e.target.files);
                    e.target.value = "";
                  }
                }}
              />
              <button
                type="button"
                disabled={uploading}
                onClick={() => fileInputRef.current?.click()}
                title="Upload files to this chat"
                className={`px-2.5 py-1 rounded-lg text-xs flex items-center gap-1.5 border cursor-pointer transition ${
                  isDark
                    ? "border-white/[0.08] text-zinc-300 hover:bg-white/[0.06]"
                    : "border-[#E7E5E4] text-zinc-600 hover:bg-stone-100"
                }`}
              >
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
                </svg>
                <span>{uploading ? "Uploading..." : "Attach"}</span>
              </button>

              <button
                type="button"
                onClick={() => setShowCodeInput((v) => !v)}
                title="Attach code snippet"
                className={`px-2.5 py-1 rounded-lg text-xs font-mono flex items-center gap-1 border cursor-pointer transition ${
                  showCodeInput
                    ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-400"
                    : isDark
                    ? "border-white/[0.08] text-zinc-300 hover:bg-white/[0.06]"
                    : "border-[#E7E5E4] text-zinc-600 hover:bg-stone-100"
                }`}
              >
                <span>&lt;/&gt;</span>
                <span>Code</span>
              </button>

              <button
                type="button"
                onClick={() => setWebSearch((v) => !v)}
                title="Toggle optional free DuckDuckGo web search"
                className={`px-2.5 py-1 rounded-lg text-xs flex items-center gap-1.5 border cursor-pointer transition ${
                  webSearch
                    ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-400"
                    : isDark
                    ? "border-white/[0.08] text-zinc-300 hover:bg-white/[0.06]"
                    : "border-[#E7E5E4] text-zinc-600 hover:bg-stone-100"
                }`}
              >
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <circle cx="12" cy="12" r="10" />
                  <line x1="2" y1="12" x2="22" y2="12" />
                  <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
                </svg>
                <span>Web</span>
              </button>
            </div>

            {busy ? (
              <button
                type="button"
                onClick={onStop}
                title="Stop generating"
                className="w-8 h-8 rounded-full bg-rose-600 hover:bg-rose-500 text-white flex items-center justify-center cursor-pointer transition shadow-sm"
              >
                <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor">
                  <rect x="5" y="5" width="14" height="14" rx="2" />
                </svg>
              </button>
            ) : (
              <button
                type="submit"
                disabled={!question.trim()}
                title="Send message"
                className="w-8 h-8 rounded-full bg-emerald-600 hover:bg-emerald-500 disabled:opacity-35 text-white flex items-center justify-center cursor-pointer transition shadow-sm"
              >
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <line x1="12" y1="19" x2="12" y2="5" />
                  <polyline points="5 12 12 5 19 12" />
                </svg>
              </button>
            )}
          </div>
        </div>
      </div>
    </form>
  );
}
