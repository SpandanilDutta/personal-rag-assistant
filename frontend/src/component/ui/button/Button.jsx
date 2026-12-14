import React from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";

export function Button({
  children,
  variant = "primary",
  className = "",
  ...props
}) {
  const { isDark } = useTheme();
  const styles =
    variant === "primary"
      ? "bg-emerald-600 hover:bg-emerald-500 text-white shadow-xs"
      : variant === "ghost"
      ? isDark
        ? "text-[#ECECF1]/80 hover:bg-white/[0.06]"
        : "text-zinc-600 hover:bg-stone-200/70"
      : isDark
      ? "border border-white/[0.1] text-[#ECECF1] hover:bg-white/[0.06]"
      : "border border-[#E7E5E4] text-[#18181B] hover:bg-stone-100";

  return (
    <button
      {...props}
      className={`px-3 py-1.5 rounded-lg text-xs font-medium disabled:opacity-45 cursor-pointer transition ${styles} ${className}`}
    >
      {children}
    </button>
  );
}
