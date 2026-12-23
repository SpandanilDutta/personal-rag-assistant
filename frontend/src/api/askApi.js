import { API_BASE_URL } from "../config/env.js";
import axiosInstance from "./Instance/axiosInstance.js";

export const askApi = {
  ask: (chatId, question, pastedCode, webSearch = false) =>
    axiosInstance.post(`/chats/${chatId}/ask`, {
      question,
      pasted_code: pastedCode?.trim() ? pastedCode : null,
      web_search: Boolean(webSearch),
    }),

  async askStream(
    chatId,
    question,
    pastedCode,
    { onMeta, onToken, onDone, onError, signal, webSearch = false }
  ) {
    const response = await fetch(`${API_BASE_URL}/chats/${chatId}/ask/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal,
      body: JSON.stringify({
        question,
        pasted_code: pastedCode?.trim() ? pastedCode : null,
        web_search: Boolean(webSearch),
      }),
    });

    if (!response.ok || !response.body) {
      let detail = `HTTP ${response.status}`;
      try {
        const errData = await response.json();
        detail = errData.detail || detail;
      } catch {
        // ignore non-json body
      }
      throw new Error(detail);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    const dispatchBlock = (block) => {
      const lines = block.split("\n");
      let eventName = "message";
      const dataLines = [];
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (!dataLines.length) return;
      const payload = JSON.parse(dataLines.join("\n"));
      if (eventName === "meta") onMeta?.(payload);
      else if (eventName === "token") onToken?.(payload.text || "");
      else if (eventName === "done") onDone?.(payload);
      else if (eventName === "error") onError?.(new Error(payload.message || "Streaming error"));
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let sepIndex;
      while ((sepIndex = buffer.indexOf("\n\n")) !== -1) {
        const block = buffer.slice(0, sepIndex).trim();
        buffer = buffer.slice(sepIndex + 2);
        if (block) dispatchBlock(block);
      }
    }
    if (buffer.trim()) {
      dispatchBlock(buffer.trim());
    }
  },
};
