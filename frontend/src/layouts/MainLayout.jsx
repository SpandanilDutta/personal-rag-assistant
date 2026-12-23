import React from "react";
import { useTheme } from "../context/ThemeContext.jsx";

export function MainLayout({
  sidebar,
  sidebarCollapsed,
  onToggleSidebar,
  activeChatTitle,
  fileCount,
  rightActions,
  error,
  onDismissError,
  children,
}) {
  const { isDark, toggleTheme } = useTheme();

  return (
    <div
      className={`flex h-screen transition-colors ${
        isDark
          ? "bg-[#121316] text-[#ECECF1]"
          : "bg-[#FAF9F6] text-[#18181B]"
      }`}
    >
      {sidebar}
      <main className="flex-1 flex flex-col min-w-0 relative">
        {/* Top Workspace Header */}
        <header
          className={`h-13 px-4 border-b flex items-center justify-between gap-3 shrink-0 ${
            isDark
              ? "border-white/[0.08] bg-[#121316]/90"
              : "border-[#E7E5E4] bg-[#FAF9F6]/90"
          }`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={onToggleSidebar}
              title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              className={`p-1.5 rounded-lg border cursor-pointer transition ${
                isDark
                  ? "border-white/[0.08] text-zinc-300 hover:bg-white/[0.06]"
                  : "border-[#E7E5E4] text-zinc-700 hover:bg-stone-200/60"
              }`}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="3" width="18" height="18" rx="2" />
                <line x1="9" y1="3" x2="9" y2="21" />
              </svg>
            </button>
            <span className="text-sm font-medium truncate">
              {activeChatTitle || "Personal RAG Workspace"}
            </span>
            {activeChatTitle && (
              <span
                className={`px-2 py-0.5 rounded-full text-[11px] font-medium border shrink-0 ${
                  isDark
                    ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/25"
                    : "bg-emerald-50 text-emerald-700 border-emerald-200"
                }`}
              >
                {fileCount} {fileCount === 1 ? "file" : "files"} indexed
              </span>
            )}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {rightActions}
            <button
              type="button"
              onClick={toggleTheme}
              className={`px-2.5 py-1 rounded-full text-xs font-medium border flex items-center gap-1.5 cursor-pointer transition ${
                isDark
                  ? "border-white/[0.1] bg-[#1A1C20] text-[#ECECF1] hover:bg-white/[0.08]"
                  : "border-[#E7E5E4] bg-white text-[#18181B] hover:bg-stone-100"
              }`}
            >
              <span>{isDark ? "☀️" : "🌙"}</span>
              <span>{isDark ? "Light" : "Dark"}</span>
            </button>
          </div>
        </header>

        {error && (
          <div className="bg-rose-950/90 border-b border-rose-800 text-rose-100 px-4 py-2 text-xs flex justify-between">
            <span>{error}</span>
            <button onClick={onDismissError} className="underline cursor-pointer">
              Dismiss
            </button>
          </div>
        )}
        {children}
      </main>
    </div>
  );
}
