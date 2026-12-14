import { useState } from "react";
import { askApi } from "../../../api/askApi.js";
import { chatApi } from "../../../api/chatApi.js";
import { useChatContext } from "../../../context/ChatContext.jsx";

export function useChatWorkspace() {
  const { chats, activeChatId, loadChat, refreshChats, setError } = useChatContext();
  const [busy, setBusy] = useState(false);

  async function createNewChat() {
    setError("");
    const title = prompt("Chat title:", `Chat ${chats.length + 1}`);
    if (title === null) return;
    const created = await chatApi.createChat(title.trim() || "New Chat");
    await refreshChats(created.id);
  }

  async function removeChat(chatId) {
    setError("");
    await chatApi.deleteChat(chatId);
    await refreshChats();
  }

  async function sendQuestion(question, pastedCode) {
    if (!activeChatId || !question.trim() || busy) return false;
    setError("");
    setBusy(true);
    try {
      await askApi.ask(activeChatId, question, pastedCode);
      await loadChat(activeChatId);
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  return { busy, createNewChat, removeChat, sendQuestion };
}
