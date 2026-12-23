import React, { useEffect, useRef, useState } from "react";
import { useTheme } from "../../../context/ThemeContext.jsx";

function formatNumber(n) {
  if (n === null || n === undefined) return "∞";
  if (n >= 1000000) return `${(n / 1000000).toFixed(1)}M`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(n);
}

export function UsageMeter({ usage }) {
  const { isDark } = useTheme();
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);

  useEffect(() => {
    function handleOutside(e) {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false);
      }
    }
    if (open) document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [open]);

  const providers = usage?.providers || [];
  const totalRequestsToday = providers.reduce((sum, p) => sum + (p.requests_used || 0), 0);
  const totalTokensToday = providers.reduce((sum, p) => sum + (p.tokens_used || 0), 0);

  return (
    <div ref={wrapRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        title="View today's LLM token & request usage"
        className={`px-2.5 py-1 rounded-full text-xs font-medium border flex items-center gap-1.5 cursor-pointer transition ${
          isDark
            ? "border-white/[0.1] bg-[#1A1C20] text-zinc-200 hover:bg-white/[0.08]"
            : "border-[#E7E5E4] bg-white text-zinc-700 hover:bg-stone-100"
        }`}
      >
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
        <span>
          {totalRequestsToday} req · {formatNumber(totalTokensToday)} tok
        </span>
      </button>

      {open && (
        <div
          className={`absolute right-0 mt-2 w-80 rounded-2xl border p-3.5 shadow-xl z-50 space-y-3 ${
            isDark
              ? "bg-[#1A1C20] border-white/[0.12] text-[#ECECF1]"
              : "bg-white border-[#E7E5E4] text-[#18181B]"
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold">Today&apos;s Usage (UTC)</span>
            <span className="text-[11px] text-zinc-500">{usage?.date_utc || "Today"}</span>
          </div>

          <div className="space-y-2.5">
            {providers.map((p) => (
              <div
                key={p.provider}
                className={`p-2.5 rounded-xl border text-xs space-y-1 ${
                  isDark
                    ? "bg-[#121316]/70 border-white/[0.07]"
                    : "bg-stone-50 border-[#E7E5E4]"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold capitalize">{p.provider}</span>
                  <span className="text-[10px] text-zinc-500">
                    {p.unlimited ? "Local / Unlimited" : "Daily Budget"}
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-zinc-400">Requests</span>
                  <span>
                    {p.requests_used} used
                    {p.unlimited
                      ? " · ∞ left"
                      : ` · ${formatNumber(p.requests_remaining)} left`}
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-zinc-400">Tokens</span>
                  <span>
                    {formatNumber(p.tokens_used)} used
                    {p.unlimited
                      ? " · ∞ left"
                      : ` · ${formatNumber(p.tokens_remaining)} left`}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
