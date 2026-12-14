import React from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";

export function TextInput({ className = "", ...props }) {
  const { isDark } = useTheme();
  return (
    <input
      {...props}
      className={`rounded-lg border px-3 py-2 text-sm focus:outline-none focus:border-emerald-500 transition ${
        isDark
          ? "bg-[#121316] border-white/[0.1] text-[#ECECF1] placeholder:text-zinc-500"
          : "bg-white border-[#E7E5E4] text-[#18181B] placeholder:text-zinc-400"
      } ${className}`}
    />
  );
}
