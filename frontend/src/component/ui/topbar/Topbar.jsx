import React from "react";

export function Topbar({ title, action }) {
  return (
    <div className="p-4 border-b border-slate-800 flex items-center justify-between">
      <h1 className="font-semibold text-sm tracking-wide text-slate-200">{title}</h1>
      {action}
    </div>
  );
}
