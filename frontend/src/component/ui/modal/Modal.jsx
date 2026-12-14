import React from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";

export function Modal({ open, onClose, title, children }) {
  const { isDark } = useTheme();
  if (!open) return null;
  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-[2px] flex items-center justify-center p-4 z-50">
      <div
        className={`border rounded-2xl w-full max-w-lg p-5 space-y-3 shadow-2xl ${
          isDark
            ? "bg-[#1A1C20] border-white/[0.1] text-[#ECECF1]"
            : "bg-white border-[#E7E5E4] text-[#18181B]"
        }`}
      >
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-sm">{title}</h2>
          <button
            onClick={onClose}
            className={`text-sm cursor-pointer px-1.5 py-0.5 rounded-md transition ${
              isDark ? "text-zinc-400 hover:text-white hover:bg-white/[0.06]" : "text-zinc-500 hover:text-zinc-900 hover:bg-stone-100"
            }`}
          >
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
