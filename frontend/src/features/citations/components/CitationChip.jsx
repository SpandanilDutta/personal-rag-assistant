import React from "react";
import { formatCitationTitle } from "../../../services/citationFormatter.js";

export function CitationChip({ citation, onClick }) {
  return (
    <button
      onClick={() => onClick(citation)}
      className="px-2 py-0.5 text-xs rounded-full bg-indigo-950 text-indigo-300 border border-indigo-800 hover:bg-indigo-900 cursor-pointer"
    >
      {formatCitationTitle(citation)}
    </button>
  );
}
