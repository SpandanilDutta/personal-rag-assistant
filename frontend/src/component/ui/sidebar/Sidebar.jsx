import React from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";

export function Sidebar({ collapsed = false, children }) {
  const { isDark } = useTheme();
  return (
    <aside
      className={`border-r flex flex-col shrink-0 transition-all duration-200 overflow-hidden ${
        collapsed ? "w-0 border-r-0" : "w-80"
      } ${
        isDark
          ? "bg-[#1A1C20] border-white/[0.08]"
          : "bg-white border-[#E7E5E4]"
      }`}
    >
      <div className="w-80 h-full flex flex-col min-h-0">{children}</div>
    </aside>
  );
}
