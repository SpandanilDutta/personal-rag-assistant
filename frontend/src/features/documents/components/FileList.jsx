import React from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";
import { formatChunkLabel } from "../../../utils/formatters.js";

export function FileList({ files, onOpen, onDelete }) {
  const { isDark } = useTheme();
  return (
    <div className="flex-1 overflow-y-auto space-y-1.5">
      {files.map((f) => (
        <div
          key={f.id}
          className={`border rounded-xl px-2.5 py-2 text-xs flex items-center justify-between gap-2 transition ${
            isDark
              ? "bg-[#121316]/80 border-white/[0.08] hover:border-white/[0.14]"
              : "bg-[#FAF9F6] border-[#E7E5E4] hover:border-stone-300"
          }`}
        >
          <div className="min-w-0">
            <div
              className={`truncate font-medium ${
                isDark ? "text-[#ECECF1]" : "text-[#18181B]"
              }`}
            >
              {f.filename}
            </div>
            <div className="text-[11px] text-zinc-500">
              {f.doc_type} · {formatChunkLabel(f.chunk_count)}
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => onOpen(f.id)}
              className="text-emerald-500 hover:text-emerald-400 font-medium cursor-pointer"
              title="View / Download"
            >
              Open
            </button>
            <button
              onClick={() => onDelete(f.id)}
              className="text-zinc-400 hover:text-rose-400 cursor-pointer"
              title="Delete file"
            >
              ✕
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
