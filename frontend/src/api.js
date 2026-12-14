const BASE = "/api";

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, options);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  listChats: () => request("/chats"),
  createChat: (title) =>
    request("/chats", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    }),
  getChat: (chatId) => request(`/chats/${chatId}`),
  deleteChat: (chatId) => request(`/chats/${chatId}`, { method: "DELETE" }),
  uploadFiles: (chatId, fileList) => {
    const form = new FormData();
    for (const file of fileList) {
      form.append("files", file);
    }
    return request(`/chats/${chatId}/upload`, {
      method: "POST",
      body: form,
    });
  },
  ingestText: (chatId, filename, content) =>
    request(`/chats/${chatId}/ingest/text`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename, content }),
    }),
  deleteFile: (chatId, fileId) =>
    request(`/chats/${chatId}/files/${fileId}`, { method: "DELETE" }),
  getFileUrl: (chatId, fileId) => request(`/chats/${chatId}/files/${fileId}/url`),
  ask: (chatId, question, pastedCode) =>
    request(`/chats/${chatId}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        pasted_code: pastedCode?.trim() ? pastedCode : null,
      }),
    }),
};
