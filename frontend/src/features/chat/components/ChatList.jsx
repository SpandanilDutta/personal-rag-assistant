import React from "react";
import { useChatContext } from "../../../context/ChatContext.jsx";

export function ChatList({ onDeleteChat }) {
  const { chats, activeChatId, loadChat } = useChatContext();

  return (
    <div className="p-2 max-h-56 overflow-y-auto border-b border-slate-800 space-y-1">
      {chats.length === 0 && (
        <p className="text-xs text-slate-400 px-2 py-2">
          No chats yet. Create one to upload docs.
        </p>
      )}
      {chats.map((c) => (
        <div
          key={c.id}
          onClick={() => loadChat(c.id)}
          className={`flex items-center justify-between px-3 py-2 rounded text-sm cursor-pointer ${
            c.id === activeChatId
              ? "bg-slate-800 text-white font-medium"
              : "text-slate-300 hover:bg-slate-800/50"
          }`}
        >
          <span className="truncate">{c.title}</span>
          <button
            onClick={(e) => {
              e.stopPropagation();
              onDeleteChat(c.id);
            }}
            className="text-xs text-slate-400 hover:text-rose-400 ml-2"
            title="Delete chat"
          >
            ✕
          </button>
        </div>
      ))}
    </div>
  );
}
