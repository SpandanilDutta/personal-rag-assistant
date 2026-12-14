import React, { useState } from "react";
import { useChatContext } from "../../../context/ChatContext.jsx";
import { useTheme } from "../../../context/ThemeContext.jsx";

export function ChatList({ onRenameChat, onDeleteChat }) {
  const { chats, activeChatId, loadChat } = useChatContext();
  const { isDark } = useTheme();
  const [editingId, setEditingId] = useState(null);
  const [draftTitle, setDraftTitle] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);

  function startEdit(chat, e) {
    e.stopPropagation();
    setConfirmDeleteId(null);
    setEditingId(chat.id);
    setDraftTitle(chat.title);
  }

  async function commitRename(chatId) {
    const trimmed = draftTitle.trim();
    if (trimmed) {
      await onRenameChat(chatId, trimmed);
    }
    setEditingId(null);
  }

  return (
    <div
      className={`p-2.5 max-h-60 overflow-y-auto border-b space-y-1 ${
        isDark ? "border-white/[0.08]" : "border-[#E7E5E4]"
      }`}
    >
      {chats.length === 0 && (
        <p className="text-xs text-zinc-500 px-2 py-2">
          No chats yet. Create one to begin.
        </p>
      )}
      {chats.map((c) => {
        const isActive = c.id === activeChatId;
        return (
          <div
            key={c.id}
            onClick={() => editingId !== c.id && loadChat(c.id)}
            className={`group flex items-center gap-2 px-2.5 py-2 rounded-xl text-sm cursor-pointer transition relative ${
              isActive
                ? isDark
                  ? "bg-white/[0.08] text-[#ECECF1] font-medium"
                  : "bg-emerald-50/90 text-[#18181B] font-medium border border-emerald-200/80"
                : isDark
                ? "text-zinc-400 hover:bg-white/[0.04] hover:text-[#ECECF1]"
                : "text-zinc-600 hover:bg-stone-100 hover:text-[#18181B]"
            }`}
          >
            {isActive && (
              <span className="w-1 h-4 rounded-full bg-emerald-500 shrink-0" />
            )}
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className={`shrink-0 ${isActive ? "text-emerald-500" : "opacity-60"}`}
            >
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
            </svg>

            {editingId === c.id ? (
              <input
                autoFocus
                value={draftTitle}
                onChange={(e) => setDraftTitle(e.target.value)}
                onClick={(e) => e.stopPropagation()}
                onBlur={() => commitRename(c.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    commitRename(c.id);
                  } else if (e.key === "Escape") {
                    setEditingId(null);
                  }
                }}
                className={`w-full text-xs px-2 py-1 rounded border focus:outline-none focus:border-emerald-500 ${
                  isDark
                    ? "bg-[#121316] border-white/[0.15] text-[#ECECF1]"
                    : "bg-white border-emerald-400 text-[#18181B]"
                }`}
              />
            ) : (
              <>
                <span className="truncate flex-1 text-[13px]">{c.title}</span>
                <div className="flex items-center gap-1 ml-1 shrink-0">
                  {confirmDeleteId === c.id ? (
                    <>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setConfirmDeleteId(null);
                          onDeleteChat(c.id);
                        }}
                        className="text-[11px] px-1.5 py-0.5 rounded bg-rose-600 text-white hover:bg-rose-500 cursor-pointer"
                      >
                        Delete
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setConfirmDeleteId(null);
                        }}
                        className="text-[11px] text-zinc-400 hover:text-zinc-200 cursor-pointer"
                      >
                        Cancel
                      </button>
                    </>
                  ) : (
                    <>
                      <button
                        type="button"
                        onClick={(e) => startEdit(c, e)}
                        className="opacity-0 group-hover:opacity-100 focus:opacity-100 p-1 rounded hover:text-emerald-400 cursor-pointer transition"
                        title="Rename chat"
                      >
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <path d="M12 20h9" />
                          <path d="M16.5 3.5a2.121 2.121 0 1 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
                        </svg>
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setConfirmDeleteId(c.id);
                        }}
                        className="opacity-0 group-hover:opacity-100 focus:opacity-100 p-1 rounded hover:text-rose-400 cursor-pointer transition"
                        title="Delete chat"
                      >
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <polyline points="3 6 5 6 21 6" />
                          <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                          <path d="M10 11v6" />
                          <path d="M14 11v6" />
                        </svg>
                      </button>
                    </>
                  )}
                </div>
              </>
            )}
          </div>
        );
      })}
    </div>
  );
}
