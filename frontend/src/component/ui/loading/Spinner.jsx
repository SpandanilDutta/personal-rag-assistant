import React from "react";

export function Spinner({ label = "Loading..." }) {
  return <span className="text-xs text-slate-400 animate-pulse">{label}</span>;
}
