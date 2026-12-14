import React from "react";

export function MainLayout({ sidebar, error, onDismissError, children }) {
  return (
    <div className="flex h-screen bg-slate-950 text-slate-100">
      {sidebar}
      <main className="flex-1 flex flex-col min-w-0">
        {error && (
          <div className="bg-rose-950/70 border-b border-rose-800 text-rose-200 px-4 py-2 text-xs flex justify-between">
            <span>{error}</span>
            <button onClick={onDismissError} className="underline">
              Dismiss
            </button>
          </div>
        )}
        {children}
      </main>
    </div>
  );
}
