import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { chatApi } from "../api/chatApi.js";

const ChatContext = createContext(null);

export function ChatProvider({ children }) {
  const [chats, setChats] = useState([]);
  const [activeChatId, setActiveChatId] = useState(null);
  const [files, setFiles] = useState([]);
  const [messages, setMessages] = useState([]);
  const [error, setError] = useState("");

  const loadChat = useCallback(async (chatId) => {
    setActiveChatId(chatId);
    const detail = await chatApi.getChat(chatId);
    setFiles(detail.files || []);
    setMessages(detail.messages || []);
  }, []);

  const refreshChats = useCallback(
    async (selectId = null) => {
      const list = await chatApi.listChats();
      setChats(list);
      const targetId = selectId || activeChatId || (list[0] && list[0].id) || null;
      if (targetId && list.some((c) => c.id === targetId)) {
        await loadChat(targetId);
      } else if (list.length > 0) {
        await loadChat(list[0].id);
      } else {
        setActiveChatId(null);
        setFiles([]);
        setMessages([]);
      }
    },
    [activeChatId, loadChat]
  );

  const updateChatTitleInList = useCallback((chatId, title) => {
    if (!title) return;
    setChats((prev) =>
      prev.map((c) => (c.id === chatId ? { ...c, title } : c))
    );
  }, []);

  useEffect(() => {
    refreshChats().catch((e) => setError(e.message));
  }, []);

  return (
    <ChatContext.Provider
      value={{
        chats,
        activeChatId,
        files,
        messages,
        error,
        setError,
        setMessages,
        loadChat,
        refreshChats,
        updateChatTitleInList,
      }}
    >
      {children}
    </ChatContext.Provider>
  );
}

export function useChatContext() {
  const ctx = useContext(ChatContext);
  if (!ctx) throw new Error("useChatContext must be used inside ChatProvider");
  return ctx;
}
