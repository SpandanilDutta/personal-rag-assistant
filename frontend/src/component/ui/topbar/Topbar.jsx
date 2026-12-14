import React from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";

export function Topbar({ title, action }) {
  const { isDark } = useTheme();
  return (
    <div
      className={`px-4 py-3.5 border-b flex items-center justify-between gap-2 ${
        isDark ? "border-white/[0.08]" : "border-[#E7E5E4]"
      }`}
    >
      <div className="flex items-center gap-2">
        <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.65)]" />
        <h1
          className={`font-semibold text-sm tracking-tight ${
            isDark ? "text-[#ECECF1]" : "text-[#18181B]"
          }`}
        >
          {title}
        </h1>
      </div>
      {action}
    </div>
  );
}
