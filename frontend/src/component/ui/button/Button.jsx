import React from "react";

export function Button({
  children,
  variant = "primary",
  className = "",
  ...props
}) {
  const styles =
    variant === "primary"
      ? "bg-indigo-600 hover:bg-indigo-500 text-white"
      : variant === "ghost"
      ? "text-slate-300 hover:bg-slate-800/70"
      : "border border-slate-700 text-slate-300 hover:bg-slate-800";

  return (
    <button
      {...props}
      className={`px-3 py-1.5 rounded-lg text-xs font-medium disabled:opacity-50 cursor-pointer transition ${styles} ${className}`}
    >
      {children}
    </button>
  );
}
