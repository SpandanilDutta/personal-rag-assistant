import React, { useEffect, useRef, useState } from "react";
import { api } from "./api.js";

export default function App() {
  const [chats, setChats] = useState([]);
  const [activeChatId, setActiveChatId] = useState(null);
  const [files, setFiles] = useState([]);
  const [messages, setMessages] = useState([]);

  const [question, setQuestion] = useState("");
  const [pastedCode, setPastedCode] = useState("");
  const [showCodeInput, setShowCodeInput] = useState(false);

  const [showPasteModal, setShowPasteModal] = useState(false);
  const [pasteName, setPasteName] = useState("notes.md");
  const [pasteContent, setPasteContent] = useState("");

  const [activeCitation, setActiveCitation] = useState(null);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState("");

  const fileInputRef = useRef(null);

  async function refreshChats(selectId = null) {
    const list = await api.listChats();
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
  }

  async function loadChat(chatId) {
    setActiveChatId(chatId);
    const detail = await api.getChat(chatId);
    setFiles(detail.files || []);
    setMessages(detail.messages || []);
  }

  useEffect(() => {
    refreshChats().catch((e) => setError(e.message));
  }, []);

  async function handleNewChat() {
    setError("");
    const title = prompt("Chat title:", `Chat ${chats.length + 1}`);
    if (title === null) return;
    const created = await api.createChat(title.trim() || "New Chat");
    await refreshChats(created.id);
  }

  async function handleDeleteChat(chatId, e) {
    e.stopPropagation();
    setError("");
    await api.deleteChat(chatId);
    await refreshChats();
  }

  async function handleUploadFiles(fileList) {
    if (!activeChatId || !fileList?.length) return;
    setError("");
    setUploading(true);
    try {
      await api.uploadFiles(activeChatId, fileList);
      await loadChat(activeChatId);
    } catch (e) {
      setError(e.message);
    } finally {
      setUploading(false);
    }
  }

  async function handlePasteSubmit(e) {
    e.preventDefault();
    if (!activeChatId || !pasteContent.trim()) return;
    setError("");
    setUploading(true);
    try {
      await api.ingestText(activeChatId, pasteName.trim() || "notes.md", pasteContent);
      setPasteContent("");
      setShowPasteModal(false);
      await loadChat(activeChatId);
    } catch (e) {
      setError(e.message);
    } finally {
      setUploading(false);
    }
  }

  async function handleDeleteFile(fileId) {
    if (!activeChatId) return;
    setError("");
    await api.deleteFile(activeChatId, fileId);
    await loadChat(activeChatId);
  }

  async function handleOpenFile(fileId) {
    if (!activeChatId) return;
    setError("");
    try {
      const res = await api.getFileUrl(activeChatId, fileId);
      window.open(res.url, "_blank", "noopener,noreferrer");
    } catch (e) {
      setError(e.message);
    }
  }

  async function handleAsk(e) {
    e.preventDefault();
    if (!activeChatId || !question.trim() || busy) return;
    setError("");
    setBusy(true);
    try {
      await api.ask(activeChatId, question, showCodeInput ? pastedCode : "");
      setQuestion("");
      setPastedCode("");
      await loadChat(activeChatId);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex h-screen bg-slate-950 text-slate-100">
      {/* Left Sidebar: Chat Switcher + Active Chat Files */}
      <aside className="w-80 border-r border-slate-800 flex flex-col bg-slate-900/60">
        <div className="p-4 border-b border-slate-800 flex items-center justify-between">
          <h1 className="font-semibold text-sm tracking-wide text-slate-200">
            Personal RAG
          </h1>
          <button
            onClick={handleNewChat}
            className="px-2.5 py-1 text-xs font-medium rounded bg-indigo-600 hover:bg-indigo-500 text-white cursor-pointer"
          >
            + New Chat
          </button>
        </div>

        {/* Chat List */}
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
                onClick={(e) => handleDeleteChat(c.id, e)}
                className="text-xs text-slate-400 hover:text-rose-400 ml-2"
                title="Delete chat"
              >
                ✕
              </button>
            </div>
          ))}
        </div>

        {/* Active Chat's Files */}
        <div className="flex-1 flex flex-col min-h-0 p-3">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Chat Files ({files.length})
            </span>
            {activeChatId && (
              <button
                onClick={() => setShowPasteModal(true)}
                className="text-xs text-indigo-400 hover:text-indigo-300 cursor-pointer"
              >
                + Paste Text/Code
              </button>
            )}
          </div>

          {activeChatId && (
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragActive(false);
                handleUploadFiles(e.dataTransfer.files);
              }}
              onClick={() => fileInputRef.current?.click()}
              className={`border border-dashed rounded-lg p-3 text-center text-xs cursor-pointer mb-3 transition ${
                dragActive
                  ? "border-indigo-400 bg-indigo-950/40 text-indigo-200"
                  : "border-slate-700 hover:border-slate-500 text-slate-400"
              }`}
            >
              {uploading
                ? "Uploading & indexing..."
                : "Drop PDF, MD, TXT, Code, Photo, or .zip here (or click)"}
              <input
                ref={fileInputRef}
                type="file"
                multiple
                className="hidden"
                onChange={(e) => handleUploadFiles(e.target.files)}
              />
            </div>
          )}

          <div className="flex-1 overflow-y-auto space-y-1.5">
            {files.map((f) => (
              <div
                key={f.id}
                className="bg-slate-900 border border-slate-800 rounded px-2.5 py-2 text-xs flex items-center justify-between gap-2"
              >
                <div className="min-w-0">
                  <div className="truncate text-slate-200 font-medium">{f.filename}</div>
                  <div className="text-[11px] text-slate-500">
                    {f.doc_type} · {f.chunk_count} chunks
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    onClick={() => handleOpenFile(f.id)}
                    className="text-indigo-400 hover:text-indigo-300 cursor-pointer"
                    title="View / Download"
                  >
                    Open
                  </button>
                  <button
                    onClick={() => handleDeleteFile(f.id)}
                    className="text-slate-500 hover:text-rose-400 cursor-pointer"
                    title="Delete file"
                  >
                    ✕
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      </aside>

      {/* Main Chat Area */}
      <main className="flex-1 flex flex-col min-w-0">
        {error && (
          <div className="bg-rose-950/70 border-b border-rose-800 text-rose-200 px-4 py-2 text-xs flex justify-between">
            <span>{error}</span>
            <button onClick={() => setError("")} className="underline">
              Dismiss
            </button>
          </div>
        )}

        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {!activeChatId && (
            <div className="h-full flex items-center justify-center text-slate-500 text-sm">
              Click "+ New Chat" in the sidebar to start.
            </div>
          )}
          {activeChatId && messages.length === 0 && (
            <div className="h-full flex items-center justify-center text-slate-500 text-sm">
              Upload documents or code to this chat, then ask a question below.
            </div>
          )}
          {messages.map((m) => (
            <div
              key={m.id}
              className={`max-w-3xl rounded-xl p-4 ${
                m.role === "user"
                  ? "ml-auto bg-indigo-950/60 border border-indigo-800/60"
                  : "mr-auto bg-slate-900 border border-slate-800"
              }`}
            >
              <div className="flex items-center gap-2 mb-1.5 text-[11px] text-slate-400">
                <span className="font-semibold uppercase">
                  {m.role === "user" ? "You" : "Assistant"}
                </span>
                {m.intent && (
                  <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                    {m.intent}
                  </span>
                )}
                {m.provider_used && (
                  <span className="px-1.5 py-0.5 rounded bg-emerald-950/80 text-emerald-300 border border-emerald-800/60">
                    {m.provider_used}
                  </span>
                )}
              </div>

              <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
                {m.content}
              </div>

              {m.pasted_code && (
                <pre className="mt-2 p-2.5 rounded bg-slate-950 border border-slate-800 text-xs overflow-x-auto text-slate-300">
                  {m.pasted_code}
                </pre>
              )}

              {m.citations && m.citations.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {m.citations.map((cit) => (
                    <button
                      key={cit.chunk_id}
                      onClick={() => setActiveCitation(cit)}
                      className="px-2 py-0.5 text-xs rounded-full bg-indigo-950 text-indigo-300 border border-indigo-800 hover:bg-indigo-900 cursor-pointer"
                    >
                      [{cit.chunk_id}]
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Input Form */}
        {activeChatId && (
          <form onSubmit={handleAsk} className="p-4 border-t border-slate-800 bg-slate-900/40">
            <div className="max-w-3xl mx-auto space-y-2">
              {showCodeInput && (
                <textarea
                  value={pastedCode}
                  onChange={(e) => setPastedCode(e.target.value)}
                  rows={4}
                  placeholder="Paste code snippet here..."
                  className="w-full rounded-lg bg-slate-950 border border-slate-700 p-2.5 text-xs font-mono text-slate-200 focus:outline-none focus:border-indigo-500"
                />
              )}
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setShowCodeInput((v) => !v)}
                  className="px-3 py-2 text-xs rounded-lg border border-slate-700 text-slate-300 hover:bg-slate-800 cursor-pointer"
                >
                  {showCodeInput ? "Hide Code" : "+ Code"}
                </button>
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask about your documents, code, or technical concepts..."
                  className="flex-1 rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
                />
                <button
                  type="submit"
                  disabled={busy}
                  className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-sm font-medium text-white cursor-pointer"
                >
                  {busy ? "Thinking..." : "Send"}
                </button>
              </div>
            </div>
          </form>
        )}
      </main>

      {/* Paste Writing / Code Modal */}
      {showPasteModal && (
        <div className="fixed inset-0 bg-black/70 flex items-center justify-center p-4 z-50">
          <form
            onSubmit={handlePasteSubmit}
            className="bg-slate-900 border border-slate-700 rounded-xl w-full max-w-lg p-5 space-y-3"
          >
            <h2 className="font-semibold text-sm">Paste Writing / Notes / Code</h2>
            <input
              value={pasteName}
              onChange={(e) => setPasteName(e.target.value)}
              placeholder="Filename (e.g. notes.md or Service.java)"
              className="w-full rounded bg-slate-950 border border-slate-700 px-3 py-2 text-sm"
            />
            <textarea
              value={pasteContent}
              onChange={(e) => setPasteContent(e.target.value)}
              rows={8}
              placeholder="Paste content to index into this chat..."
              className="w-full rounded bg-slate-950 border border-slate-700 p-3 text-xs font-mono"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowPasteModal(false)}
                className="px-3 py-1.5 text-xs rounded border border-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={uploading}
                className="px-3 py-1.5 text-xs rounded bg-indigo-600 text-white"
              >
                Save & Index
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Citation Passage Drawer */}
      {activeCitation && (
        <div className="fixed inset-0 bg-black/70 flex justify-end z-50">
          <div className="bg-slate-900 border-l border-slate-700 w-full max-w-md p-5 flex flex-col">
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-semibold text-sm text-indigo-300">
                [{activeCitation.chunk_id}]
              </h3>
              <button
                onClick={() => setActiveCitation(null)}
                className="text-slate-400 hover:text-white text-sm"
              >
                ✕
              </button>
            </div>
            <div className="text-xs text-slate-400 mb-3 space-y-0.5">
              {activeCitation.source_file && <div>Source: {activeCitation.source_file}</div>}
              {activeCitation.section_title && <div>Section: {activeCitation.section_title}</div>}
              {activeCitation.page != null && <div>Page: {activeCitation.page}</div>}
              {activeCitation.score != null && <div>Score: {activeCitation.score}</div>}
            </div>
            <pre className="flex-1 overflow-y-auto whitespace-pre-wrap text-xs bg-slate-950 border border-slate-800 rounded p-3 text-slate-200">
              {activeCitation.text || "(Passage text not stored for this citation.)"}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
