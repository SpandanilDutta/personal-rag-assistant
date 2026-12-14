import React from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";

export function CitationChip({ citation, index, onClick }) {
  const { isDark } = useTheme();
  const sourceLabel = citation.source_file || citation.chunk_id;
  const subLabel =
    citation.page != null
      ? `p.${citation.page}`
      : citation.section_title || citation.chunk_id;

  return (
    <button
      type="button"
      onClick={() => onClick(citation)}
      className={`group text-left px-3 py-2 rounded-xl border cursor-pointer transition flex items-start gap-2 max-w-[230px] ${
        isDark
          ? "bg-[#1A1C20] border-white/[0.08] hover:border-emerald-500/50 hover:bg-white/[0.04]"
          : "bg-white border-[#E7E5E4] hover:border-emerald-500/60 hover:bg-stone-50 shadow-2xs"
      }`}
    >
      <span
        className={`w-5 h-5 rounded-md text-[10px] font-semibold flex items-center justify-center shrink-0 mt-0.5 ${
          isDark
            ? "bg-emerald-500/15 text-emerald-300"
            : "bg-emerald-50 text-emerald-700"
        }`}
      >
        {index != null ? index + 1 : "↗"}
      </span>
      <div className="min-w-0">
        <div
          className={`text-[11px] font-medium truncate ${
            isDark ? "text-[#ECECF1]" : "text-[#18181B]"
          }`}
        >
          {sourceLabel}
        </div>
        <div className="text-[10px] text-zinc-500 truncate">{subLabel}</div>
      </div>
    </button>
  );
}
