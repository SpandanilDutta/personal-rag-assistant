import React from "react";

export function Sidebar({ children }) {
  return (
    <aside className="w-80 border-r border-slate-800 flex flex-col bg-slate-900/60">
      {children}
    </aside>
  );
}
