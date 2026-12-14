import React, { useRef, useState } from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";

const FILE_PILLS = ["PDF", "MD", "Code", "OCR", "ZIP"];

export function FileDropzone({ uploading, onFiles }) {
  const { isDark } = useTheme();
  const [dragActive, setDragActive] = useState(false);
  const inputRef = useRef(null);

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDragActive(true);
      }}
      onDragLeave={() => setDragActive(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragActive(false);
        onFiles(e.dataTransfer.files);
      }}
      onClick={() => inputRef.current?.click()}
      className={`border border-dashed rounded-xl p-3 text-center cursor-pointer mb-3 transition ${
        dragActive
          ? "border-emerald-500 bg-emerald-500/10 text-emerald-400"
          : isDark
          ? "border-white/[0.12] bg-[#121316]/60 hover:border-emerald-500/50 text-zinc-400"
          : "border-[#E7E5E4] bg-[#FAF9F6] hover:border-emerald-500/60 text-zinc-600"
      }`}
    >
      <div className="flex flex-col items-center gap-1.5">
        <svg
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          className="text-emerald-500"
        >
          <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
          <polyline points="17 8 12 3 7 8" />
          <line x1="12" y1="3" x2="12" y2="15" />
        </svg>
        <span className="text-xs font-medium">
          {uploading ? "Uploading & indexing..." : "Drop files or click to upload"}
        </span>
        <div className="flex flex-wrap justify-center gap-1 mt-0.5">
          {FILE_PILLS.map((pill) => (
            <span
              key={pill}
              className={`px-1.5 py-0.5 rounded text-[10px] font-mono border ${
                isDark
                  ? "bg-white/[0.04] border-white/[0.08] text-zinc-400"
                  : "bg-white border-[#E7E5E4] text-zinc-500"
              }`}
            >
              {pill}
            </span>
          ))}
        </div>
      </div>
      <input
        ref={inputRef}
        type="file"
        multiple
        className="hidden"
        onChange={(e) => onFiles(e.target.files)}
      />
    </div>
  );
}
