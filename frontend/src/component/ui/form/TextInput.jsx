import React from "react";

export function TextInput({ className = "", ...props }) {
  return (
    <input
      {...props}
      className={`rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-indigo-500 ${className}`}
    />
  );
}
