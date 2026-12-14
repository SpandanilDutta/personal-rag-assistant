import React from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";
import { formatCitationTitle } from "../../../services/citationFormatter.js";

export function CitationDrawer({ citation, onClose }) {
  const { isDark } = useTheme();
  if (!citation) return null;

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-[2px] flex justify-end z-50">
      <div
        className={`border-l w-full max-w-md p-5 flex flex-col shadow-2xl ${
          isDark
            ? "bg-[#1A1C20] border-white/[0.08] text-[#ECECF1]"
            : "bg-white border-[#E7E5E4] text-[#18181B]"
        }`}
      >
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold text-sm text-emerald-500">
            {formatCitationTitle(citation)}
          </h3>
          <button
            onClick={onClose}
            className={`text-sm cursor-pointer px-1.5 py-0.5 rounded-md transition ${
              isDark ? "text-zinc-400 hover:text-white hover:bg-white/[0.06]" : "text-zinc-500 hover:text-zinc-900 hover:bg-stone-100"
            }`}
          >
            ✕
          </button>
        </div>
        <div className="text-xs text-zinc-500 mb-3 space-y-0.5">
          {citation.source_file && <div>Source: {citation.source_file}</div>}
          {citation.section_title && <div>Section: {citation.section_title}</div>}
          {citation.page != null && <div>Page: {citation.page}</div>}
          {citation.score != null && <div>Score: {citation.score}</div>}
        </div>
        <pre
          className={`flex-1 overflow-y-auto whitespace-pre-wrap text-xs border rounded-xl p-3.5 font-mono ${
            isDark
              ? "bg-[#121316] border-white/[0.08] text-zinc-200"
              : "bg-[#FAF9F6] border-[#E7E5E4] text-zinc-800"
          }`}
        >
          {citation.text || "(Passage text not stored for this citation.)"}
        </pre>
      </div>
    </div>
  );
}
