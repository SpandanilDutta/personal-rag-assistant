import React, { useRef, useState } from "react";
import { ALLOWED_EXTENSIONS_LABEL } from "../../../constants/files.js";

export function FileDropzone({ uploading, onFiles }) {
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
      className={`border border-dashed rounded-lg p-3 text-center text-xs cursor-pointer mb-3 transition ${
        dragActive
          ? "border-indigo-400 bg-indigo-950/40 text-indigo-200"
          : "border-slate-700 hover:border-slate-500 text-slate-400"
      }`}
    >
      {uploading ? "Uploading & indexing..." : `Drop ${ALLOWED_EXTENSIONS_LABEL} (or click)`}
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
