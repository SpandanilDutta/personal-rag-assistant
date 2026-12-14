import React from "react";
import { formatCitationTitle } from "../../../services/citationFormatter.js";

export function CitationDrawer({ citation, onClose }) {
  if (!citation) return null;

  return (
    <div className="fixed inset-0 bg-black/70 flex justify-end z-50">
      <div className="bg-slate-900 border-l border-slate-700 w-full max-w-md p-5 flex flex-col">
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold text-sm text-indigo-300">
            {formatCitationTitle(citation)}
          </h3>
          <button onClick={onClose} className="text-slate-400 hover:text-white text-sm">
            ✕
          </button>
        </div>
        <div className="text-xs text-slate-400 mb-3 space-y-0.5">
          {citation.source_file && <div>Source: {citation.source_file}</div>}
          {citation.section_title && <div>Section: {citation.section_title}</div>}
          {citation.page != null && <div>Page: {citation.page}</div>}
          {citation.score != null && <div>Score: {citation.score}</div>}
        </div>
        <pre className="flex-1 overflow-y-auto whitespace-pre-wrap text-xs bg-slate-950 border border-slate-800 rounded p-3 text-slate-200">
          {citation.text || "(Passage text not stored for this citation.)"}
        </pre>
      </div>
    </div>
  );
}
