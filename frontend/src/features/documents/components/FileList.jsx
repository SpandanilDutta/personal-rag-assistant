import React from "react";
import { formatChunkLabel } from "../../../utils/formatters.js";

export function FileList({ files, onOpen, onDelete }) {
  return (
    <div className="flex-1 overflow-y-auto space-y-1.5">
      {files.map((f) => (
        <div
          key={f.id}
          className="bg-slate-900 border border-slate-800 rounded px-2.5 py-2 text-xs flex items-center justify-between gap-2"
        >
          <div className="min-w-0">
            <div className="truncate text-slate-200 font-medium">{f.filename}</div>
            <div className="text-[11px] text-slate-500">
              {f.doc_type} · {formatChunkLabel(f.chunk_count)}
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => onOpen(f.id)}
              className="text-indigo-400 hover:text-indigo-300 cursor-pointer"
              title="View / Download"
            >
              Open
            </button>
            <button
              onClick={() => onDelete(f.id)}
              className="text-slate-500 hover:text-rose-400 cursor-pointer"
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
