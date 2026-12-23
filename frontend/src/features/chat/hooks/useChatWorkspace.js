import { useRef, useState } from "react";
import { askApi } from "../../../api/askApi.js";
import { chatApi } from "../../../api/chatApi.js";
import { useChatContext } from "../../../context/ChatContext.jsx";

export function useChatWorkspace({ onAfterAsk } = {}) {
  const {
    chats,
    activeChatId,
    setMessages,
    refreshChats,
    updateChatTitleInList,
    setError,
  } = useChatContext();
  const [busy, setBusy] = useState(false);
  const abortRef = useRef(null);

  async function createNewChat() {
    setError("");
    const created = await chatApi.createChat(`Chat ${chats.length + 1}`);
    await refreshChats(created.id);
  }

  async function renameChat(chatId, title) {
    setError("");
    try {
      const updated = await chatApi.renameChat(chatId, title);
      updateChatTitleInList(chatId, updated.title);
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    }
  }

  async function removeChat(chatId) {
    setError("");
    await chatApi.deleteChat(chatId);
    await refreshChats();
  }

  function stopStreaming() {
    abortRef.current?.abort();
  }

  async function sendQuestion(question, pastedCode, webSearch = false) {
    if (!activeChatId || !question.trim() || busy) return false;
    setError("");
    setBusy(true);

    const controller = new AbortController();
    abortRef.current = controller;

    const tempUserId = `temp-user-${Date.now()}`;
    const tempAssistantId = `temp-assistant-${Date.now()}`;

    setMessages((prev) => [
      ...prev,
      {
        id: tempUserId,
        chat_id: activeChatId,
        role: "user",
        content: question,
        pasted_code: pastedCode?.trim() ? pastedCode : null,
        citations: [],
      },
      {
        id: tempAssistantId,
        chat_id: activeChatId,
        role: "assistant",
        content: "",
        citations: [],
        intent: "",
        provider_used: "",
        cache_hit: false,
        isStreaming: true,
      },
    ]);

    let streamError = null;
    try {
      await askApi.askStream(activeChatId, question, pastedCode, {
        signal: controller.signal,
        webSearch,
        onMeta: (meta) => {
          if (meta.chat_title) {
            updateChatTitleInList(activeChatId, meta.chat_title);
          }
          setMessages((prev) =>
            prev.map((m) =>
              m.id === tempAssistantId
                ? {
                    ...m,
                    intent: meta.intent || "",
                    provider_used: meta.provider_used || "",
                    cache_hit: Boolean(meta.cache_hit),
                  }
                : m
            )
          );
        },
        onToken: (text) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === tempAssistantId ? { ...m, content: m.content + text } : m
            )
          );
        },
        onDone: (done) => {
          if (done.chat_title) {
            updateChatTitleInList(activeChatId, done.chat_title);
          }
          setMessages((prev) =>
            prev.map((m) =>
              m.id === tempAssistantId
                ? {
                    ...m,
                    id: done.message_id || tempAssistantId,
                    content: done.cleaned_answer ?? m.content,
                    citations: done.citations || [],
                    intent: done.intent || m.intent,
                    provider_used: done.provider_used || m.provider_used,
                    cache_hit: Boolean(done.cache_hit),
                    usage: done.usage || null,
                    web_sources: done.web_sources || [],
                    isStreaming: false,
                  }
                : m
            )
          );
        },
        onError: (err) => {
          streamError = err;
        },
      });
      if (streamError) throw streamError;
      onAfterAsk?.();
      return true;
    } catch (e) {
      if (e?.name === "AbortError") {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === tempAssistantId ? { ...m, isStreaming: false } : m
          )
        );
        return true;
      }
      setError(e.message);
      setMessages((prev) => prev.filter((m) => m.id !== tempAssistantId));
      return false;
    } finally {
      abortRef.current = null;
      setBusy(false);
    }
  }

  return { busy, createNewChat, renameChat, removeChat, sendQuestion, stopStreaming };
}
